import csv
import io
import json
from datetime import date, timedelta
from pathlib import Path
from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from openpyxl import Workbook

from . import forecasting as calc
from .ingest import ingest
from .store import session, uid, valid

app=FastAPI(title="Электропотребление",version="0.5")
basic=HTTPBasic()

@app.exception_handler(ValueError)
async def bad_request(_,exc):
    return JSONResponse({"detail":str(exc)},status_code=422)

def user(credentials:HTTPBasicCredentials=Depends(basic)):
    with session() as db:
        records=db.rows("SELECT login,secret,role FROM app_user WHERE login=?", (credentials.username,))
        if not records or not valid(credentials.password,records[0]["secret"]):
            raise HTTPException(401,"Проверьте логин и пароль.",headers={"WWW-Authenticate":"Basic"})
    return records[0]["login"]

def background(task, actor, action, fn, *args):
    try:
        result=fn(actor,*args)
        payload={"status":"done","result":result}
    except Exception as exc:
        payload={"status":"failed","detail":str(exc)}
    with session() as db:
        db.audit(actor,"job."+task,json.dumps(payload,ensure_ascii=False))

def queue(tasks,actor,action,fn,*args):
    task=uid()
    with session() as db:
        db.audit(actor,"job."+task,json.dumps({"status":"queued","operation":action}))
    tasks.add_task(background,task,actor,action,fn,*args)
    return {"job":task}

@app.get("/")
def index(actor=Depends(user)):
    with session() as db:
        db.audit(actor,"login","web")
    return FileResponse(Path(__file__).with_name("index.html"))

@app.get("/health")
def health():
    return {"status":"ok"}

@app.get("/jobs/{task}")
def job(task:str,actor=Depends(user)):
    with session() as db:
        rows=db.rows("SELECT detail FROM audit_event WHERE actor=? AND action=? ORDER BY at_time DESC LIMIT 1",
                     (actor,"job."+task))
    if not rows:
        raise HTTPException(404,"Задание не найдено.")
    return json.loads(rows[0]["detail"])

@app.post("/imports",status_code=202)
def upload(tasks:BackgroundTasks,file:UploadFile=File(...),step:int=Form(60),mapping:str=Form("{}"),actor=Depends(user)):
    data=file.file.read(10_000_001)
    if len(data)>10_000_000:
        raise HTTPException(413,"Допустимый размер файла — 10 МБ.")
    names=json.loads(mapping)
    if not isinstance(names,dict) or not all(isinstance(s,str) for s in names.values()):
        raise ValueError("Ожидается словарь соответствия столбцов.")
    return queue(tasks,actor,"import",ingest,file.filename or "",data,step,names)

@app.get("/meters")
def meters(actor=Depends(user)):
    with session() as db:
        return db.rows("SELECT meter.id,meter.name,site.name AS site FROM meter JOIN site ON meter.site_id=site.id ORDER BY site.name,meter.name")

@app.get("/profile")
def profile(meter:str,start:date,end:date,actor=Depends(user)):
    if not 0 <= (end-start).days <= 365:
        raise ValueError("Выберите от одного до 366 календарных дней.")
    with session() as db:
        zone=calc.zone_for(db,meter)
        begin=calc.midnight(start,zone)
        finish=calc.midnight(end+timedelta(days=1),zone)
        values=calc.series(db,meter,begin,finish)
    expected=int((finish-begin)/calc.HOUR)
    hours=[]
    days={}
    for i in range(expected):
        t=begin+i*calc.HOUR
        local=t.astimezone(zone)
        value=values.get(t)
        hours.append({"ts":local.isoformat(),"kwh":value})
        row=days.setdefault(local.date().isoformat(),{"known_kwh":None,"observed":0,"expected":0})
        row["expected"]+=1
        if value is not None:
            row["observed"]+=1
            row["known_kwh"]=(row["known_kwh"] or 0)+value
    for row in days.values():
        if row["known_kwh"] is not None:
            row["known_kwh"]=round(row["known_kwh"],6)
    return {"coverage":len(values)/expected,"days":days,"hours":hours}

@app.post("/models",status_code=202)
def training(meter:str,end:date,tasks:BackgroundTasks,actor=Depends(user)):
    return queue(tasks,actor,"train",calc.train,meter,end)

@app.post("/models/{version}/publish")
def publication(version:str,actor=Depends(user)):
    return calc.publish(actor,version)

@app.post("/forecasts")
def prediction(meter:str,day:date,actor=Depends(user)):
    try:
        return calc.forecast(actor,meter,day)
    except ValueError as exc:
        with session() as db:
            db.audit(actor,"forecast.failed",str(exc))
        raise

@app.post("/forecasts/{run}/score")
def score(run:str,actor=Depends(user)):
    return calc.evaluate(actor,run)

@app.get("/forecasts/{run}")
def view(run:str,actor=Depends(user)):
    with session() as db:
        head,lines=calc.report(db,run)
        return {"forecast":head,"hours":lines,"scores":db.rows("SELECT * FROM quality_score WHERE forecast_id=?",(run,))}

@app.get("/forecasts/{run}/export/{fmt}")
def export(run:str,fmt:str,actor=Depends(user)):
    with session() as db:
        head,lines=calc.report(db,run)
        zone=calc.zone_for(db,head["meter_id"])
        site=db.rows("SELECT site_id FROM meter WHERE id=?",(head["meter_id"],))[0]["site_id"]
        columns=["site_id","meter_id","target_day","method","model_version","timestamp","forecast_kwh","baseline_kwh","actual_kwh","error_kwh"]
        rows=[columns]+[[site,head["meter_id"],str(head["target_day"]),head["method"],head["model_id"] or "seasonal-v1",
                        r["ts"],r["prediction"],r["baseline"],r["actual"],r["error"]] for r in lines]
        if fmt=="csv":
            out=io.StringIO()
            csv.writer(out).writerows(rows)
            data=out.getvalue().encode("utf-8-sig")
            mime="text/csv"
        elif fmt=="xlsx":
            book=Workbook()
            for row in rows:
                book.active.append(row)
            dest=io.BytesIO()
            book.save(dest)
            data=dest.getvalue()
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        else:
            raise ValueError("Допустимые форматы — CSV и XLSX.")
        db.audit(actor,"export."+fmt,run)
    return Response(data,media_type=mime,headers={"Content-Disposition":f'attachment; filename="forecast-{run}.{fmt}"'})

@app.get("/admin/audit")
def audit(actor=Depends(user)):
    with session() as db:
        if db.rows("SELECT role FROM app_user WHERE login=?",(actor,))[0]["role"]!="admin":
            raise HTTPException(403,"Нужна роль администратора.")
        return db.rows("SELECT at_time,actor,action,detail FROM audit_event ORDER BY at_time DESC LIMIT 200")
