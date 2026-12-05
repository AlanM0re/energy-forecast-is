"""Формирует воспроизводимые искусственные измерения для учебной точки."""
import csv
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
from math import cos,pi

folder=Path(__file__).parent
start=datetime(2026,1,1,tzinfo=ZoneInfo("Asia/Novosibirsk"))
for filename,dates in [("history.csv",range(94*24)),("fact.csv",range(94*24,95*24))]:
    with (folder/filename).open("w",encoding="utf-8",newline="") as f:
        writer=csv.writer(f)
        writer.writerow(["meter_id","timestamp","consumption_kwh"])
        for i in dates:
            t=start+timedelta(hours=i)
            kwh=54+0.19*(i//24)+7*cos(2*pi*(t.hour-15)/24)+(4 if t.weekday()<5 else 0)
            writer.writerow(["M01",t.isoformat(),f"{kwh:.3f}"])
