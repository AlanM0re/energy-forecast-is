"""Общий слой транзакций. PostgreSQL для сервера, SQLite для автономной демонстрации."""
import hashlib
import hmac
import os
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(os.getenv("ENERGY_DATA", ROOT / "var"))
DATA.mkdir(parents=True, exist_ok=True)

def uid():
    return uuid4().hex

def now():
    return datetime.now(timezone.utc).isoformat()

def encode(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 600_000)
    return salt + "." + digest.hex()

def valid(password, stored):
    return hmac.compare_digest(encode(password, stored.split(".")[0]), stored)

class Store:
    def __init__(self, connection, postgres):
        self.connection = connection
        self.postgres = postgres

    def execute(self, query, args=()):
        if self.postgres:
            query = query.replace("?", "%s")
        return self.connection.execute(query, args)

    def rows(self, query, args=()):
        return [dict(row) for row in self.execute(query, args).fetchall()]

    def audit(self, actor, action, detail):
        self.execute("INSERT INTO audit_event VALUES (?,?,?,?,?)", (uid(), actor, now(), action, detail))

@contextmanager
def session():
    url = os.getenv("DATABASE_URL")
    if url:
        import psycopg
        from psycopg.rows import dict_row
        conn = psycopg.connect(url, row_factory=dict_row)
    else:
        conn = sqlite3.connect(DATA / "demo.sqlite", timeout=30)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
    try:
        yield Store(conn, bool(url))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

def init():
    with session() as db:
        for query in (ROOT / "db/001_schema.sql").read_text(encoding="utf-8").split(";"):
            if query.strip():
                db.execute(query)
        db.execute("INSERT INTO site VALUES (?,?,?) ON CONFLICT DO NOTHING", ("NSK","Новосибирск","Asia/Novosibirsk"))
        db.execute("INSERT INTO meter (id,site_id,name) VALUES (?,?,?) ON CONFLICT DO NOTHING", ("M01","NSK","Учебная точка"))
