"""Access the existing laboratory engine in a single-user workspace."""

import json
import os
import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from app import forecasting as calc
from app import main as api
from app import store
from app.ingest import ingest

ROOT = store.ROOT
ZONE = ZoneInfo("Asia/Novosibirsk")
ACTOR = "local"


def open_workspace(root, demo):
    """Call only between jobs. Each workspace owns its database and ML artifacts."""
    folder = Path(root) / ("example" if demo else "personal")
    folder.mkdir(exist_ok=True, parents=True)
    store.DATA = calc.DATA = folder
    store.init()
    with store.session() as db:
        if not db.rows("SELECT login FROM app_user WHERE login=?", (ACTOR,)):
            # Local Windows session, no listening service or shared password.
            db.execute(
                "INSERT INTO app_user VALUES (?,?,?)",
                (ACTOR, store.encode(os.urandom(32).hex()), "admin"),
            )
        if not demo:
            db.execute("UPDATE meter SET name='Основная точка' WHERE id='M01' AND name='Учебная точка'")
        db.audit(ACTOR, "login", "GridTensor")
        seed = demo and not db.rows("SELECT 1 FROM measurement WHERE meter_id='M01' LIMIT 1")
    if seed:
        import_file(ROOT / "examples/history.csv")


def add_meter(code, name):
    if not re.fullmatch(r"[a-zA-Zа-яА-ЯёЁ0-9][a-zA-Zа-яА-ЯёЁ0-9._-]{0,39}", code):
        raise ValueError(
            "Код точки должен начинаться с буквы или цифры. Допустимы до 40 букв, цифр, точек, дефисов и подчёркиваний."
        )
    if not 1 <= len(name) <= 64:
        raise ValueError("Введите название длиной до 64 символов.")
    with store.session() as db:
        if db.rows("SELECT id FROM meter WHERE id=?", (code,)):
            raise ValueError("Точка с таким кодом уже есть.")
        db.execute("INSERT INTO meter (id,site_id,name) VALUES (?,?,?)", (code, "NSK", name))
        db.audit(ACTOR, "meter.add", code)


def meters():
    return api.meters(ACTOR)


def latest(meter):
    with store.session() as db:
        r = db.rows("SELECT MAX(ts) AS last FROM measurement WHERE meter_id=?", (meter,))[0]
    return local(r["last"]).date() if r["last"] else None


def local(stamp):
    return datetime.fromisoformat(stamp).astimezone(ZONE)


def import_file(path, step=60, mapping=None):
    path = Path(path)
    with path.open("rb") as f:
        content = f.read(10_000_001)
    if len(content) > 10_000_000:
        raise ValueError("Размер файла превышает 10 МБ.")
    return ingest(ACTOR, path.name, content, step, mapping)


def imports():
    with store.session() as db:
        return db.rows(
            "SELECT created_at,filename,status,note FROM import_batch ORDER BY created_at DESC LIMIT 100"
        )


def profile(meter, start, end):
    return api.profile(meter, start, end, ACTOR)


def models(meter):
    with store.session() as db:
        rows = db.rows("SELECT * FROM model_version WHERE meter_id=? ORDER BY created_at DESC", (meter,))
    for row in rows:
        row.update(json.loads(row["validation"]))
    return rows


def train(meter, day):
    return calc.train(ACTOR, meter, day)


def publish(version):
    return calc.publish(ACTOR, version)


def predict(meter, day):
    return api.prediction(meter, day, ACTOR)


def history(meter):
    with store.session() as db:
        return db.rows(
            """SELECT f.id, f.target_day, f.method, f.created_at, f.model_id,
                           SUM(h.prediction) AS total, s.wape, s.n
                           FROM forecast f JOIN forecast_hour h ON f.id=h.forecast_id
                           LEFT JOIN quality_score s ON s.forecast_id=f.id AND s.method='all'
                           WHERE f.meter_id=? GROUP BY f.id ORDER BY f.created_at DESC""",
            (meter,),
        )


def report(run):
    return api.view(run, ACTOR)


def evaluate(run):
    return calc.evaluate(ACTOR, run)


def export(run, fmt):
    return api.export(run, fmt, ACTOR).body


def audit():
    return api.audit(ACTOR)
