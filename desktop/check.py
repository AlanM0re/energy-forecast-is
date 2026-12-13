"""Integration check run inside the packaged EXE, against temporary data."""

import csv
import io
import json
import sys
import time
from datetime import date

from openpyxl import Workbook, load_workbook
from PySide6.QtCore import QDate

from . import data
from .window import Window


def exercise(app, root, result):
    failures = []
    original_hook = sys.excepthook
    sys.excepthook = lambda typ, value, tb: failures.append(value)
    win = Window(root)
    win.resize(1240, 780)
    win.show()

    def idle():
        deadline = time.monotonic() + 80
        while True:
            app.processEvents()
            if failures:
                raise failures[0]
            if win.job is None:
                break
            if time.monotonic() > deadline:
                raise TimeoutError("Worker timeout")
            time.sleep(0.015)
        app.processEvents()

    def click(btn):
        assert btn.isEnabled()
        btn.click()
        idle()

    def grab(name):
        idle()
        if result.parent.is_dir():
            assert win.grab().save(str(result.parent / (name + ".png")))
        if failures:
            raise failures[0]

    try:
        idle()
        assert win.last == date(2026, 4, 4) and win.viewtable.rowCount() == 24
        grab("overview")
        click(win.tabs.button(1))
        assert win.charttabs.currentIndex() == 1
        win.from_field.setDate(QDate(2026, 4, 1))
        click(win.apply_btn)
        assert win.viewtable.rowCount() == 4
        click(win.nav[3])
        click(win.forecast_btn)
        base = win.run_id
        assert data.report(base)["forecast"]["method"] == "seasonal-v1"
        click(win.score_btn)
        assert data.evaluate(base)["status"] == "waiting"
        click(win.nav[2])
        click(win.train_btn)
        m = data.models("M01")[0]
        assert m["ml"]["n"] == 72 and m["state"] == "candidate"
        click(win.publish_btn)
        assert data.models("M01")[0]["state"] == "published"
        grab("models")
        click(win.nav[3])
        click(win.forecast_btn)
        run = win.run_id
        assert data.report(run)["forecast"]["method"] == "hgb-v1"
        click(win.nav[1])
        click(win.fact_btn)
        assert win.last == date(2026, 4, 5)
        click(win.fact_btn)
        assert json.loads(data.imports()[0]["note"])["repeated"] == 24
        click(win.nav[4])
        assert win.history_table.rowCount() == 2
        click(win.open_btn)
        assert win.run_id == run
        click(win.score_btn)
        grab("forecast")
        scores = data.report(run)["scores"]
        score = next(s for s in scores if s["method"] == "all")
        assert score["n"] == 24 and score["wape"] < 0.2
        assert abs(data.evaluate(base)["all"]["mae"] - 1.33) < 1e-6
        csv_rows = list(csv.reader(io.StringIO(data.export(run, "csv").decode("utf-8-sig"))))
        xlsx = load_workbook(io.BytesIO(data.export(run, "xlsx"))).active
        assert len(csv_rows) == xlsx.max_row == 25
        assert csv_rows[0] == [c.value for c in xlsx[1]]
        assert all(r[8] for r in csv_rows[1:])
        click(win.nav[5])
        assert any(r["action"] == "export.xlsx" for r in data.audit())
        click(win.nav[6])
        click(win.switch)
        assert not win.demo and win.last is None and not data.history("M01")
        data.add_meter("M02", "Мой счётчик")
        win.set_meter("M02")
        click(win.nav[1])
        file = root / "полчаса.xlsx"
        book = Workbook()
        book.active.append(["Точка", "Время", "кВт"])
        for t in ("00:00", "00:30"):
            book.active.append(["M02", "2026-03-01T" + t + ":00+07:00", 2.5])
        book.save(file)
        win.import_path(file, 30, {"meter_id": "Точка", "timestamp": "Время", "consumption_kwh": "кВт"})
        idle()
        assert win.last == date(2026, 3, 1)
        assert data.profile("M02", win.last, win.last)["hours"][0]["kwh"] == 5
        click(win.nav[3])
        click(win.forecast_btn)
        assert win.notice.objectName() == "error" and not data.history("M02")
        click(win.switch)
        assert win.demo and len(data.history("M01")) == 2
        idle()
        result.write_text(
            json.dumps(
                {
                    "status": "passed",
                    "validation_hours": 72,
                    "actual_hours": score["n"],
                    "wape": score["wape"],
                    "mae": score["mae"],
                    "rmse": score["rmse"],
                    "csv_rows": len(csv_rows),
                    "xlsx_rows": xlsx.max_row,
                    "workspace_isolation": True,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
    finally:
        sys.excepthook = original_hook
        win.close()
