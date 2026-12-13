import csv
import io
import json
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from zipfile import ZipFile

from openpyxl import load_workbook
from .store import now, session, uid

COLUMNS = ["meter_id", "timestamp", "consumption_kwh"]

def read_table(name, data):
    if Path(name).suffix.lower() == ".csv":
        stream = io.StringIO(data.decode("utf-8-sig"), newline="")
        header = stream.readline()
        stream.seek(0)

        def field_count(separator):
            return len(next(csv.reader([header], delimiter=separator), []))

        delimiter = max((",", ";"), key=field_count)
        reader = csv.reader(stream, delimiter=delimiter, strict=True)
        try:
            yield from reader
        except csv.Error as exc:
            raise ValueError(f"Строка {reader.line_num}: проверьте кавычки в CSV.") from exc
    elif Path(name).suffix.lower() == ".xlsx":
        with ZipFile(io.BytesIO(data)) as archive:
            if sum(rec.file_size for rec in archive.infolist()) > 60_000_000:
                raise ValueError("Слишком большой объём распакованных данных.")
        book = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        try:
            yield from book.worksheets[0].values
        finally:
            book.close()
    else:
        raise ValueError("Требуется CSV или XLSX.")

def parse(name, data, step, mapping):
    if step not in (30,60):
        raise ValueError("Шаг исходных интервалов должен составлять 30 или 60 минут.")
    rows = iter(read_table(name, data))
    header = list(next(rows, ()))
    cols = [mapping.get(key,key) for key in COLUMNS]
    if len(set(cols)) != 3 or any(header.count(k) != 1 for k in cols):
        raise ValueError("Отсутствуют обязательные столбцы или их имена неоднозначны.")
    indexes = [header.index(k) for k in cols]
    groups = defaultdict(dict)
    for line, row in enumerate(rows, 2):
        try:
            meter, ts, value = (row[i] for i in indexes)
            stamp = datetime.fromisoformat(str(ts))
            if stamp.utcoffset() is None or meter is None or not str(meter).strip():
                raise ValueError
            stamp = stamp.astimezone(timezone.utc)
            value = Decimal(str(value))
            if (stamp.minute % step or stamp.second or stamp.microsecond or not value.is_finite()
                    or value < 0 or value >= 10**12 or value != value.quantize(Decimal("0.000001"))):
                raise ValueError
        except Exception as exc:
            raise ValueError(f"Строка {line}: проверьте точку, время с поясом, расход.") from exc
        code = str(meter).strip()
        parts = groups[code, stamp.replace(minute=0)]
        if stamp.minute in parts:
            raise ValueError(f"Строка {line}: повтор интервала {code}, {stamp.isoformat()}.")
        parts[stamp.minute] = value
    if not groups:
        raise ValueError("Файл не содержит измерений.")
    values = {}
    hours = defaultdict(list)
    for key, parts in groups.items():
        if len(parts) != 60 // step:
            code, hour = key
            missing = hour.replace(minute=30 if 0 in parts else 0)
            raise ValueError(f"Точка {code}: отсутствует интервал {missing.isoformat()}.")
        amount = sum(parts.values())
        if amount >= 10**12:
            raise ValueError("Часовой расход превышает допустимую разрядность.")
        values[key] = amount
        hours[key[0]].append(key[1])
    expected = sum(int((max(v)-min(v)).total_seconds() // 3600)+1 for v in hours.values())
    return values, expected

def ingest(actor, name, data, step=60, mapping=None):
    batch, created = uid(), now()
    def save(db, status, note):
        db.execute("INSERT INTO import_batch VALUES (?,?,?,?,?,?,?)",
                   (batch, actor, created, name, data, status, note))
        db.audit(actor, "import." + status, batch)
    try:
        values, expected = parse(name,data,step,mapping or {})
        with session() as db:
            known = {r["id"] for r in db.rows("SELECT id FROM meter")}
            if any(k[0] not in known for k in values):
                raise ValueError("В справочнике отсутствует точка учёта.")
            save(db,"accepted","")
            added = 0
            for (meter,stamp), value in sorted(values.items()):
                key = (meter,stamp.isoformat())
                cur = db.execute("INSERT INTO measurement VALUES (?,?,?,?) ON CONFLICT DO NOTHING",
                                 (*key,str(value),batch))
                if cur.rowcount:
                    added += 1
                else:
                    existing = db.rows("SELECT kwh FROM measurement WHERE meter_id=? AND ts=?",key)[0]
                    if Decimal(str(existing["kwh"])) != value:
                        raise ValueError(f"Конфликт сохранённого значения: {meter}, {stamp.isoformat()}")
            report = dict(added=added, repeated=len(values)-added, missing=expected-len(values),
                          coverage=round(len(values)/expected,6))
            db.execute("UPDATE import_batch SET note=? WHERE id=?", (json.dumps(report),batch))
    except Exception as error:
        with session() as db:
            save(db,"rejected",str(error)[:1000])
        raise ValueError(f"Импорт {batch} отклонён. {error}") from error
    return {"id":batch, **report}
