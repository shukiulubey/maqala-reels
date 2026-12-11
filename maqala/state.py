"""SQLite record of every article seen, so nothing is made or published twice."""
from __future__ import annotations

import sqlite3
import time
from contextlib import contextmanager

from .config import settings

DB = settings.data_dir / "state.sqlite"

SCHEMA = """
CREATE TABLE IF NOT EXISTS articles (
  url        TEXT PRIMARY KEY,
  title      TEXT,
  status     TEXT NOT NULL,          -- seen | pending | preview | rendered | published | partial | failed
  attempts   INTEGER NOT NULL DEFAULT 0,
  video      TEXT,
  youtube_id TEXT,
  ig_media_id TEXT,
  error      TEXT,
  created    REAL NOT NULL,
  updated    REAL NOT NULL
);
"""


@contextmanager
def db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    try:
        yield con
        con.commit()
    finally:
        con.close()


def get(url: str):
    with db() as con:
        return con.execute("SELECT * FROM articles WHERE url=?", (url,)).fetchone()


def upsert(url: str, **fields) -> None:
    now = time.time()
    with db() as con:
        row = con.execute("SELECT url FROM articles WHERE url=?", (url,)).fetchone()
        if row is None:
            fields.setdefault("status", "pending")
            cols = ["url", "created", "updated", *fields]
            con.execute(
                f"INSERT INTO articles ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
                (url, now, now, *fields.values()),
            )
        elif fields:
            sets = ",".join(f"{k}=?" for k in fields)
            con.execute(f"UPDATE articles SET {sets}, updated=? WHERE url=?", (*fields.values(), now, url))


def bump_attempts(url: str) -> int:
    with db() as con:
        con.execute("UPDATE articles SET attempts=attempts+1, updated=? WHERE url=?", (time.time(), url))
        return con.execute("SELECT attempts FROM articles WHERE url=?", (url,)).fetchone()[0]


def by_status(*statuses: str):
    with db() as con:
        q = f"SELECT * FROM articles WHERE status IN ({','.join('?' * len(statuses))}) ORDER BY created"
        return con.execute(q, statuses).fetchall()
