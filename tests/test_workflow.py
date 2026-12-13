"""Запуск на временной SQLite или в выделенной пустой тестовой PostgreSQL."""
import io
import os
import tempfile
import unittest
from unittest.mock import patch

from datetime import date
from pathlib import Path
from fastapi.testclient import TestClient
from openpyxl import load_workbook

TEST_DIR=tempfile.TemporaryDirectory()
os.environ["ENERGY_DATA"]=TEST_DIR.name
# Тест никогда не использует производственную переменную DATABASE_URL.
if "TEST_DATABASE_URL" in os.environ:
    os.environ["DATABASE_URL"]=os.environ["TEST_DATABASE_URL"]
else:
    os.environ.pop("DATABASE_URL",None)

from app.main import app
from app.store import ROOT, encode, init, session
from app.forecasting import metrics

class Scenario(unittest.TestCase):
    def test_operator(self):
        # Другой тест мог импортировать app.store до установки ENERGY_DATA.
        self.enterContext(patch("app.store.DATA", Path(TEST_DIR.name)))
        init()
        with session() as db:
            if db.rows("SELECT id FROM import_batch"):
                self.fail("Используйте пустую тестовую БД.")
            db.execute("INSERT INTO app_user VALUES (?,?,?)",("test",encode("demo-test-only"),"specialist"))
        c=TestClient(app)
        c.auth=("test","demo-test-only")
        self.assertEqual(c.get("/").status_code,200)
        self.assertEqual(c.get("/admin/audit").status_code,403)
        def upload(filename,data):
            req=c.post("/imports",files={"file":(filename,data)})
            self.assertEqual(req.status_code,202,req.text)
            return c.get("/jobs/"+req.json()["job"]).json()
        history=(ROOT/"examples/history.csv").read_bytes()
        self.assertEqual(upload("history.csv",history)["result"]["added"],2256)
        self.assertEqual(upload("history.csv",history)["result"]["repeated"],2256)
        bad=b"meter_id,timestamp,consumption_kwh\nM01,2025-12-01T00:00:00+07:00,6\nM01,2026-01-01T00:00:00+07:00,99\n"
        self.assertEqual(upload("bad.csv",bad)["status"],"failed")
        with session() as db:
            self.assertEqual(db.rows("SELECT COUNT(*) AS n FROM measurement")[0]["n"],2256)
        profile=c.get("/profile?meter=M01&start=2026-04-04&end=2026-04-04").json()
        self.assertEqual(profile["coverage"],1)
        args={"meter":"M01","day":"2026-04-05"}
        run=c.post("/forecasts",params=args).json()
        self.assertEqual(run["method"],"seasonal-v1")
        self.assertEqual(c.post("/forecasts/"+run["id"]+"/score").json()["n"],0)
        q=c.post("/models",params={"meter":"M01","end":args["day"]}).json()
        outcome=c.get("/jobs/"+q["job"]).json()
        self.assertEqual(outcome["status"],"done",outcome)
        candidate=outcome["result"]
        selected=c.post("/models/"+candidate["id"]+"/publish").json()
        second=c.post("/forecasts",params=args).json()
        self.assertEqual(second["method"],selected["method"])
        self.assertEqual(upload("fact.csv",(ROOT/"examples/fact.csv").read_bytes())["result"]["added"],24)
        scores=c.post("/forecasts/"+run["id"]+"/score").json()
        ml_scores=c.post("/forecasts/"+second["id"]+"/score").json()
        self.assertEqual(scores["all"]["n"],24)
        self.assertAlmostEqual(scores["all"]["mae"],1.33,places=5)
        for fmt in ("csv","xlsx"):
            r=c.get("/forecasts/"+run["id"]+"/export/"+fmt)
            self.assertEqual(r.status_code,200)
            n=len(r.text.splitlines()) if fmt=="csv" else load_workbook(io.BytesIO(r.content)).active.max_row
            self.assertEqual(n,25)
        print("BASE",run,scores["all"])
        print("VALIDATION",candidate["ml"],candidate["baseline"])
        print("PUBLISHED",second,ml_scores["all"])

    def test_zero_denominator(self):
        self.assertEqual(metrics([0,0],[1,1]),{"n":2,"mae":1,"rmse":1,"wape":None})
