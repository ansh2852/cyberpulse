"""
Storage. We use SQLite: one file on disk, no server to install.

Three tables:
  incidents      every news story or ransomware claim we have collected
  source_status  when each source last worked, for the "updated X min ago" strip
  ai_summaries   the saved AI summary of each story, so each one is only made once

Plus a word search index over the stories (story_search), for "ask the news".

Swapping to PostgreSQL later only means changing this file.
"""
import logging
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
    site_summary TEXT DEFAULT '',    -- the news site's own 1 to 3 sentences about the story, from its feed
    source_count INTEGER DEFAULT 1,  -- how many different news sites ran this story (more = more trustworthy)
    is_sample    INTEGER DEFAULT 0   -- 1 for the built-in sample data
);
CREATE INDEX IF NOT EXISTS idx_incidents_country_time ON incidents (country, published_at);

CREATE TABLE IF NOT EXISTS ai_summaries (
    incident_id  TEXT PRIMARY KEY,
    source_hash  TEXT NOT NULL,      -- fingerprint of the text the summary was made from; new text means a new summary
    summary      TEXT,               -- the two sentences, or NULL if the summary was rejected
    flagged      TEXT DEFAULT '',    -- made-up details the check found, e.g. "number: 14"
    model        TEXT,
    created_at   TEXT
);

CREATE TABLE IF NOT EXISTS source_status (
    source        TEXT PRIMARY KEY,
    last_success  TEXT,
    last_error    TEXT,
    first_success TEXT   -- when this source first worked: the start of our history
);
"""


# Word search over the stories, using SQLite's built-in full-text search (FTS5).
# It's like the index at the back of a book: for every word, which stories use it.
# "porter" means it knows word endings, so "hospitals" also finds "hospital".
# content='incidents' means the text itself stays in the incidents table; this only keeps the index.
# The three triggers keep the index up to date whenever a story is added, changed or deleted.
SEARCH_SCHEMA = """
CREATE VIRTUAL TABLE IF NOT EXISTS story_search USING fts5(
    title, site_summary, details,
    content='incidents', content_rowid='rowid',
    tokenize='porter unicode61 remove_diacritics 2'
);
CREATE TRIGGER IF NOT EXISTS story_search_add AFTER INSERT ON incidents BEGIN
    INSERT INTO story_search (rowid, title, site_summary, details)
    VALUES (new.rowid, new.title, new.site_summary, new.details);
END;
CREATE TRIGGER IF NOT EXISTS story_search_remove AFTER DELETE ON incidents BEGIN
    INSERT INTO story_search (story_search, rowid, title, site_summary, details)
    VALUES ('delete', old.rowid, old.title, old.site_summary, old.details);
END;
CREATE TRIGGER IF NOT EXISTS story_search_change AFTER UPDATE ON incidents BEGIN
    INSERT INTO story_search (story_search, rowid, title, site_summary, details)
    VALUES ('delete', old.rowid, old.title, old.site_summary, old.details);
    INSERT INTO story_search (rowid, title, site_summary, details)
    VALUES (new.rowid, new.title, new.site_summary, new.details);
END;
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
        # Databases made before site_summary existed get the new column added.
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(incidents)")}
        if "site_summary" not in columns:
            conn.execute("ALTER TABLE incidents ADD COLUMN site_summary TEXT DEFAULT ''")
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(source_status)")}
        if "first_success" not in columns:
            conn.execute("ALTER TABLE source_status ADD COLUMN first_success TEXT")
        try:
            conn.executescript(SEARCH_SCHEMA)
            # Rebuild the index from the stories at every start, so stories saved before the
            # index existed are searchable too. It takes well under a second.
            conn.execute("INSERT INTO story_search (story_search) VALUES ('rebuild')")
        except sqlite3.OperationalError as error:  # a SQLite built without word search
            logging.getLogger("cyberpulse").warning("Word search isn't available, so 'ask the news' is off: %s", error)


def save_incidents(incidents: list[dict]) -> int:
    """Insert new incidents. If we already have one, keep it but raise its
    source_count when more sites have now reported it. Returns how many were new."""
    defaults = {"category": "cyber", "details": "", "site_summary": "", "url": None, "is_sample": 0, "source_count": 1}
    with connect() as conn:
        before = conn.execute("SELECT COUNT(*) FROM incidents").fetchone()[0]
        conn.executemany(
            """INSERT INTO incidents
               (id, category, kind, country, title, url, source, published_at, details, site_summary,
                source_count, is_sample)
               VALUES (:id, :category, :kind, :country, :title, :url, :source, :published_at, :details,
                       :site_summary, :source_count, :is_sample)
               ON CONFLICT(id) DO UPDATE SET
                 source_count = MAX(incidents.source_count, excluded.source_count),
                 -- a story first seen as a bare GDELT headline gains the site's summary when a feed has it
                 site_summary = CASE WHEN COALESCE(incidents.site_summary, '') = ''
                                     THEN excluded.site_summary ELSE incidents.site_summary END""",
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
            """INSERT INTO source_status (source, last_success, last_error, first_success) VALUES (?, ?, ?, ?)
               ON CONFLICT(source) DO UPDATE SET
                 last_success  = COALESCE(excluded.last_success, source_status.last_success),
                 last_error    = excluded.last_error,
                 first_success = COALESCE(source_status.first_success, excluded.first_success)""",
            (source, success_time, error, success_time),
        )


def collecting_since() -> str | None:
    """When the app first collected news. Stories dated earlier (old feed items, a week of
    catch-up on the first run) don't mean we were watching back then."""
    with connect() as conn:
        row = conn.execute("SELECT MIN(first_success) FROM source_status WHERE source != 'sample'").fetchone()
        return row[0]


def delete_incidents(ids: list[str]):
    with connect() as conn:
        for start in range(0, len(ids), 500):
            chunk = ids[start:start + 500]
            marks = ",".join("?" * len(chunk))
            conn.execute(f"DELETE FROM incidents WHERE id IN ({marks})", chunk)
            conn.execute(f"DELETE FROM ai_summaries WHERE incident_id IN ({marks})", chunk)


def source_statuses() -> list[dict]:
    with connect() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM source_status ORDER BY source")]


def clear_sample_data():
    with connect() as conn:
        conn.execute("DELETE FROM incidents WHERE is_sample = 1")
        conn.execute("DELETE FROM source_status WHERE source = 'sample'")


# ------------------------------------------------------------ AI summaries

def saved_summaries(ids: list[str]) -> dict[str, dict]:
    """The saved AI summary rows for these stories, keyed by story id."""
    if not ids:
        return {}
    found = {}
    with connect() as conn:
        for start in range(0, len(ids), 500):  # SQLite limits how many ? one query can have
            chunk = ids[start:start + 500]
            marks = ",".join("?" * len(chunk))
            for r in conn.execute(f"SELECT * FROM ai_summaries WHERE incident_id IN ({marks})", chunk):
                found[r["incident_id"]] = dict(r)
    return found


def save_summary(incident_id: str, source_hash: str, summary: str | None, flagged: list[str], model: str, when: str):
    with connect() as conn:
        conn.execute(
            """INSERT INTO ai_summaries (incident_id, source_hash, summary, flagged, model, created_at)
               VALUES (?, ?, ?, ?, ?, ?)
               ON CONFLICT(incident_id) DO UPDATE SET source_hash = excluded.source_hash,
                 summary = excluded.summary, flagged = excluded.flagged,
                 model = excluded.model, created_at = excluded.created_at""",
            (incident_id, source_hash, summary, "; ".join(flagged), model, when),
        )
