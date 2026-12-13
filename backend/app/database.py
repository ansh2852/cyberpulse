"""
Storage. We use SQLite: one file on disk, no server to install.

Two tables:
  incidents      every news story or ransomware claim we have collected
  source_status  when each source last worked, for the "updated X min ago" strip

Swapping to PostgreSQL later only means changing this file.
"""
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

DB_PATH = Path(os.getenv("DB_PATH", Path(__file__).parent.parent / "cyberpulse.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS incidents (
    id           TEXT PRIMARY KEY,   -- made from the url or victim name, so the same story is only saved once
    category     TEXT NOT NULL DEFAULT 'cyber',  -- room to add other news topics later
    kind         TEXT NOT NULL,      -- 'news' or 'ransomware'
    country      TEXT NOT NULL,      -- two-letter code, e.g. 'AU'
    title        TEXT NOT NULL,
    url          TEXT,
    source       TEXT,               -- e.g. 'abc.net.au' or 'ransomware.live'
    published_at TEXT NOT NULL,      -- ISO time in UTC, e.g. '2026-12-13T05:00:00+00:00'
    details      TEXT,               -- extra text (description, group name) used for the rating
    source_count INTEGER DEFAULT 1,  -- how many different news sites ran this story (more = more trustworthy)
    is_sample    INTEGER DEFAULT 0   -- 1 for the built-in sample data
);
CREATE INDEX IF NOT EXISTS idx_incidents_country_time ON incidents (country, published_at);

CREATE TABLE IF NOT EXISTS source_status (
    source       TEXT PRIMARY KEY,
    last_success TEXT,
    last_error   TEXT
);
"""


@contextmanager
def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row  # rows behave like dicts
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    with connect() as conn:
        conn.executescript(SCHEMA)


def save_incidents(incidents: list[dict]) -> int:
    """Insert new incidents. If we already have one, keep it but raise its
    source_count when more sites have now reported it. Returns how many were new."""
    defaults = {"category": "cyber", "details": "", "url": None, "is_sample": 0, "source_count": 1}
    with connect() as conn:
        before = conn.execute("SELECT COUNT(*) FROM incidents").fetchone()[0]
        conn.executemany(
            """INSERT INTO incidents
               (id, category, kind, country, title, url, source, published_at, details, source_count, is_sample)
               VALUES (:id, :category, :kind, :country, :title, :url, :source, :published_at, :details,
                       :source_count, :is_sample)
               ON CONFLICT(id) DO UPDATE SET
                 source_count = MAX(incidents.source_count, excluded.source_count)""",
            [{**defaults, **i} for i in incidents],
        )
        after = conn.execute("SELECT COUNT(*) FROM incidents").fetchone()[0]
        return after - before


def incidents_since(since_iso: str, country: str | None = None) -> list[dict]:
    query = "SELECT * FROM incidents WHERE published_at >= ?"
    params: list = [since_iso]
    if country:
        query += " AND country = ?"
        params.append(country)
    query += " ORDER BY published_at DESC"
    with connect() as conn:
        return [dict(r) for r in conn.execute(query, params)]


def oldest_incident_time() -> str | None:
    with connect() as conn:
        row = conn.execute("SELECT MIN(published_at) FROM incidents").fetchone()
        return row[0]


def mark_source(source: str, success_time: str | None = None, error: str | None = None):
    with connect() as conn:
        conn.execute(
            """INSERT INTO source_status (source, last_success, last_error) VALUES (?, ?, ?)
               ON CONFLICT(source) DO UPDATE SET
                 last_success = COALESCE(excluded.last_success, source_status.last_success),
                 last_error   = excluded.last_error""",
            (source, success_time, error),
        )


def source_statuses() -> list[dict]:
    with connect() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM source_status ORDER BY source")]


def clear_sample_data():
    with connect() as conn:
        conn.execute("DELETE FROM incidents WHERE is_sample = 1")
        conn.execute("DELETE FROM source_status WHERE source = 'sample'")
