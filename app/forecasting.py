import hashlib
import json
from datetime import datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
import joblib
import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from threadpoolctl import threadpool_limits

from .store import DATA, now, session, uid

HOUR = timedelta(hours=1)
DAY = 24 * HOUR
UTC = timezone.utc

def as_utc(value):
    return datetime.fromisoformat(str(value)).astimezone(UTC)

def zone_for(db, meter):
    rows = db.rows("SELECT zone FROM site JOIN meter ON meter.site_id=site.id WHERE meter.id=?", (meter,))
    if not rows:
        raise ValueError("Точка учёта отсутствует.")
    return ZoneInfo(rows[0]["zone"])

def midnight(day, zone):
    return datetime.combine(day, time(), zone).astimezone(UTC)

def series(db, meter, start, end):
    rows = db.rows("SELECT ts,kwh FROM measurement WHERE meter_id=? AND ts>=? AND ts<? ORDER BY ts",
                   (meter, start.isoformat(), end.isoformat()))
    return {as_utc(r["ts"]):float(r["kwh"]) for r in rows}

def signature(history):
    return hashlib.sha256("".join(f"{t.isoformat()} {v:.6f}\n" for t,v in sorted(history.items())).encode()).hexdigest()

def metrics(actual, predicted):
    a, p = np.array(actual,dtype=float), np.array(predicted,dtype=float)
    errors = abs(a-p)
    return dict(n=len(a),mae=float(errors.mean()),rmse=float(np.sqrt((errors**2).mean())),
                wape=float(100*errors.sum()/abs(a).sum()) if abs(a).sum() else None)

def features(t, history, zone):
    local = t.astimezone(zone)
    return [local.hour,local.weekday(),history.get(t-DAY,np.nan),history.get(t-7*DAY,np.nan)]

def fit(history, times, zone):
    model = HistGradientBoostingRegressor(max_iter=70, max_leaf_nodes=15, random_state=42)
    model.fit([features(t,history,zone) for t in times],[history[t] for t in times])
    return model

def train(actor, meter, end_day):
    with session() as db:
        zone = zone_for(db,meter)
        end = midnight(end_day,zone)
        start = end-90*DAY
        history = series(db,meter,start-7*DAY,end)
        first = db.rows("SELECT MIN(ts) AS first FROM measurement WHERE meter_id=?", (meter,))[0]["first"]
    if not first or as_utc(first)>start or sum(t>=start for t in history)<0.95*2160:
        raise ValueError("Требуются 90 суток истории и не менее 2052 часов из последних 2160.")
    actual, learned, baseline = [], [], []
    times = sorted(t for t in history if start<=t<end)
    with threadpool_limits(limits=1):
        for days_back in (3,2,1):
            cutoff = end - days_back*DAY
            model = fit(history,[t for t in times if t<cutoff],zone)
            test = [t for t in times if cutoff<=t<cutoff+DAY and t-7*DAY in history]
            if test:
                learned.extend(model.predict([features(t,history,zone) for t in test]).clip(min=0))
                actual.extend(history[t] for t in test)
                baseline.extend(history[t-7*DAY] for t in test)
        if not actual:
            raise ValueError("Нет сопоставимых часов в контрольном периоде.")
        ml, base = metrics(actual,learned), metrics(actual,baseline)
        eligible = ml["wape"] is not None and ml["wape"] < base["wape"]
        model = fit(history,times,zone)
    version = uid()
    path = DATA / (version + ".joblib")
    joblib.dump(model,path)
    report = dict(ml=ml, baseline=base, train_from=start.isoformat(), validation_from=(end-3*DAY).isoformat(),
                  validation_until=end.isoformat(), parameters=model.get_params(), seed=42)
    try:
        with session() as db:
            db.execute("INSERT INTO model_version VALUES (?,?,?,?,?,?,?,?)", (version,meter,now(),end.isoformat(),
                       signature(history),path.name,json.dumps(report),"candidate" if eligible else "baseline"))
            db.audit(actor,"train",version)
    except Exception:
        path.unlink(missing_ok=True)
        raise
    return {"id":version,"eligible":eligible,**report}

def publish(actor, version):
    with session() as db:
        rows=db.rows("SELECT * FROM model_version WHERE id=?", (version,))
        if not rows or rows[0]["state"] not in ("candidate","baseline"):
            raise ValueError("Для публикации требуется проверенный кандидат.")
        row=rows[0]
        if db.postgres:
            db.execute("SELECT id FROM meter WHERE id=? FOR UPDATE",(row["meter_id"],))
        db.execute("UPDATE model_version SET state='archived' WHERE meter_id=? AND state='published'",(row["meter_id"],))
        method="seasonal-v1"
        if row["state"]=="candidate":
            db.execute("UPDATE model_version SET state='published' WHERE id=?",(version,))
            method="hgb-v1"
        db.audit(actor,"publish",version+" "+method)
    return {"method":method}

def forecast(actor, meter, day):
    with session() as db:
        zone=zone_for(db,meter)
        start=midnight(day,zone)
        if midnight(day+DAY,zone)-start != DAY:
            raise ValueError("Для выбранных местных суток число часов отличается от 24.")
        history=series(db,meter,start-7*DAY,start)
        times=[start+i*HOUR for i in range(24)]
        base=[history.get(t-7*DAY) for t in times]
        rows=db.rows("SELECT * FROM model_version WHERE meter_id=? AND state='published' AND cutoff<=?",
                     (meter,start.isoformat()))
        values=None
        version=None
        if rows and history:
            try:
                model=joblib.load(DATA/rows[0]["artifact"])
                with threadpool_limits(limits=1):
                    values=model.predict([features(t,history,zone) for t in times]).clip(min=0).tolist()
                version=rows[0]["id"]
            except (OSError,ValueError,EOFError,ImportError):
                db.audit(actor,"model.unavailable",rows[0]["id"])
        if values is None:
            if None in base:
                raise ValueError("Для сезонного прогноза нужны все 24 соответствующих часа прошлой недели.")
            values=base
        method="hgb-v1" if version else "seasonal-v1"
        run=uid()
        db.execute("INSERT INTO forecast VALUES (?,?,?,?,?,?,?)",
                   (run,meter,version,method,day.isoformat(),now(),signature(history)))
        for t, predicted, seasonal in zip(times,values,base):
            db.execute("INSERT INTO forecast_hour VALUES (?,?,?,?)",(run,t.isoformat(),round(predicted,6),seasonal))
        db.audit(actor,"forecast",run)
    return {"id":run,"method":method,"hours":24,"total_kwh":round(sum(round(v,6) for v in values),6)}

REPORT_SQL = """SELECT h.ts,h.prediction,h.baseline,m.kwh AS actual
 FROM forecast_hour h JOIN forecast f ON f.id=h.forecast_id
 LEFT JOIN measurement m ON m.meter_id=f.meter_id AND m.ts=h.ts
 WHERE h.forecast_id=? ORDER BY h.ts"""

def report(db, run):
    header=db.rows("SELECT * FROM forecast WHERE id=?",(run,))
    if not header:
        raise ValueError("Прогноз не найден.")
    row=header[0]
    zone=zone_for(db,row["meter_id"])
    lines=db.rows(REPORT_SQL,(run,))
    for line in lines:
        line["ts"]=as_utc(line["ts"]).astimezone(zone).isoformat()
        for col in ("prediction","baseline","actual"):
            if line[col] is not None:
                line[col]=float(line[col])
        line["error"]=None if line["actual"] is None else round(line["actual"]-line["prediction"],6)
    return row,lines

def evaluate(actor, run):
    with session() as db:
        _,lines=report(db,run)
        paired=[r for r in lines if r["actual"] is not None]
        if not paired:
            return {"status":"waiting","n":0}
        common=[r for r in paired if r["baseline"] is not None]
        def score(rows,col):
            return metrics([r["actual"] for r in rows],[r[col] for r in rows])
        result={"all":score(paired,"prediction")}
        if common:
            result.update(model_common=score(common,"prediction"),seasonal_common=score(common,"baseline"))
        for method,s in result.items():
            db.execute("""INSERT INTO quality_score VALUES (?,?,?,?,?,?,?)
             ON CONFLICT(forecast_id,method) DO UPDATE SET n=excluded.n,mae=excluded.mae,
             rmse=excluded.rmse,wape=excluded.wape,evaluated_at=excluded.evaluated_at""",
             (run,method,s["n"],s["mae"],s["rmse"],s["wape"],now()))
        db.audit(actor,"evaluate",run)
    return result
