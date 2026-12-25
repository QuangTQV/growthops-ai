import sqlite3
from contextlib import contextmanager

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS ad_daily(day TEXT, channel TEXT, campaign TEXT, spend INTEGER, impressions INTEGER,
  clicks INTEGER, orders INTEGER, revenue INTEGER, PRIMARY KEY(day, campaign));
CREATE TABLE IF NOT EXISTS customers(id INTEGER PRIMARY KEY, name TEXT, phone TEXT);
CREATE TABLE IF NOT EXISTS orders(code TEXT PRIMARY KEY, customer_id INTEGER, day TEXT, amount INTEGER, channel TEXT, status TEXT);
CREATE TABLE IF NOT EXISTS kocs(id INTEGER PRIMARY KEY, handle TEXT UNIQUE, platform TEXT, niche TEXT,
  followers INTEGER, engagement REAL, fee INTEGER);
CREATE TABLE IF NOT EXISTS bookings(id INTEGER PRIMARY KEY, koc_id INTEGER, day TEXT, fee INTEGER, views INTEGER,
  orders INTEGER, revenue INTEGER);
CREATE TABLE IF NOT EXISTS content(id INTEGER PRIMARY KEY, product TEXT, channel TEXT, body TEXT, source TEXT,
  status TEXT DEFAULT 'draft', created_at TEXT DEFAULT CURRENT_TIMESTAMP, reviewed_by TEXT);
CREATE TABLE IF NOT EXISTS users(name TEXT PRIMARY KEY, salt BLOB, hash BLOB);
CREATE TABLE IF NOT EXISTS failures(key TEXT, at REAL);
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY);
"""


@contextmanager
def connect():
    path = config.db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    try:
        con.executescript(SCHEMA)
        with con:
            yield con
    finally:
        con.close()


def rows(sql: str, *args) -> list[dict]:
    with connect() as con:
        return [dict(r) for r in con.execute(sql, args)]
