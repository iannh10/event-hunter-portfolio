"""
Database layer for the conference scraper.
SQLite is the source of truth. The xlsx export (export_xlsx.py) reads from this.
"""
import sqlite3
from pathlib import Path
from datetime import datetime, timezone

DB_PATH = Path(__file__).parent / "db" / "conferences.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    event_id TEXT PRIMARY KEY,          -- stable slug, e.g. "cmworld_2026"
    name TEXT NOT NULL,
    dates TEXT,
    location TEXT,
    focus_area TEXT,
    est_attendees TEXT,
    lineup_status TEXT,                 -- Confirmed lineup / Partial lineup / Unconfirmed
    speaker_source_url TEXT,
    event_url TEXT,
    notes TEXT,
    last_checked_at TEXT,
    last_changed_at TEXT
);

CREATE TABLE IF NOT EXISTS speakers (
    speaker_key TEXT PRIMARY KEY,        -- hash of event_id + name + session, stable across runs
    event_id TEXT NOT NULL,
    name TEXT NOT NULL,
    title TEXT,
    company TEXT,
    session_topic TEXT,
    profile_url TEXT,
    source_url TEXT,
    first_seen_at TEXT,
    last_seen_at TEXT,
    is_active INTEGER DEFAULT 1,         -- 0 if no longer found on a subsequent crawl
    FOREIGN KEY (event_id) REFERENCES events(event_id)
);

CREATE TABLE IF NOT EXISTS change_log (
    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id TEXT NOT NULL,
    change_type TEXT NOT NULL,           -- speaker_added / speaker_removed / status_changed / event_field_changed / fetch_error
    detail TEXT,
    occurred_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS page_cache (
    source_url TEXT PRIMARY KEY,
    content_hash TEXT NOT NULL,
    last_fetched_at TEXT
);
"""


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def get_conn():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    conn = get_conn()
    conn.executescript(SCHEMA)
    conn.commit()
    conn.close()


def upsert_event(conn, event: dict):
    """Insert or update an event row. Logs a change if any tracked field differs."""
    cur = conn.execute("SELECT * FROM events WHERE event_id = ?", (event["event_id"],))
    existing = cur.fetchone()
    ts = now_iso()

    tracked_fields = ["dates", "location", "lineup_status", "speaker_source_url", "event_url"]

    if existing is None:
        conn.execute(
            """INSERT INTO events
               (event_id, name, dates, location, focus_area, est_attendees,
                lineup_status, speaker_source_url, event_url, notes,
                last_checked_at, last_changed_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (event["event_id"], event["name"], event.get("dates"), event.get("location"),
             event.get("focus_area"), event.get("est_attendees"), event.get("lineup_status"),
             event.get("speaker_source_url"), event.get("event_url"), event.get("notes"),
             ts, ts)
        )
        log_change(conn, event["event_id"], "event_field_changed", "New event added to tracking")
        return

    changed_fields = []
    for f in tracked_fields:
        old_val = existing[f]
        new_val = event.get(f)
        if (old_val or "") != (new_val or ""):
            changed_fields.append(f"{f}: '{old_val}' -> '{new_val}'")

    conn.execute(
        """UPDATE events SET name=?, dates=?, location=?, focus_area=?, est_attendees=?,
           lineup_status=?, speaker_source_url=?, event_url=?, notes=?, last_checked_at=?
           WHERE event_id=?""",
        (event["name"], event.get("dates"), event.get("location"), event.get("focus_area"),
         event.get("est_attendees"), event.get("lineup_status"), event.get("speaker_source_url"),
         event.get("event_url"), event.get("notes"), ts, event["event_id"])
    )

    if changed_fields:
        conn.execute("UPDATE events SET last_changed_at=? WHERE event_id=?", (ts, event["event_id"]))
        log_change(conn, event["event_id"], "event_field_changed", "; ".join(changed_fields))


def upsert_speakers(conn, event_id: str, speakers: list[dict], source_url: str):
    """
    Reconcile the freshly-scraped speaker list against what's stored.
    New speakers are inserted, missing ones are marked inactive (not deleted,
    so we keep history), and all currently-seen ones get last_seen_at bumped.
    """
    ts = now_iso()
    seen_keys = set()

    for sp in speakers:
        key = speaker_key(event_id, sp["name"], sp.get("session_topic", ""))
        seen_keys.add(key)
        cur = conn.execute("SELECT * FROM speakers WHERE speaker_key = ?", (key,))
        existing = cur.fetchone()
        if existing is None:
            conn.execute(
                """INSERT INTO speakers
                   (speaker_key, event_id, name, title, company, session_topic,
                    profile_url, source_url, first_seen_at, last_seen_at, is_active)
                   VALUES (?,?,?,?,?,?,?,?,?,?,1)""",
                (key, event_id, sp["name"], sp.get("title"), sp.get("company"),
                 sp.get("session_topic"), sp.get("profile_url"), source_url, ts, ts)
            )
            log_change(conn, event_id, "speaker_added",
                       f"{sp['name']} ({sp.get('company', 'unknown company')})")
        else:
            conn.execute(
                """UPDATE speakers SET title=?, company=?, profile_url=?, source_url=?,
                   last_seen_at=?, is_active=1 WHERE speaker_key=?""",
                (sp.get("title"), sp.get("company"), sp.get("profile_url"), source_url, ts, key)
            )

    cur = conn.execute(
        "SELECT speaker_key, name, company FROM speakers WHERE event_id = ? AND is_active = 1",
        (event_id,)
    )
    for row in cur.fetchall():
        if row["speaker_key"] not in seen_keys:
            conn.execute("UPDATE speakers SET is_active=0 WHERE speaker_key=?", (row["speaker_key"],))
            log_change(conn, event_id, "speaker_removed",
                       f"{row['name']} ({row['company'] or 'unknown company'}) no longer listed")


def speaker_key(event_id: str, name: str, session_topic: str) -> str:
    import hashlib
    raw = f"{event_id}|{name.strip().lower()}|{(session_topic or '').strip().lower()}"
    return hashlib.sha256(raw.encode()).hexdigest()[:24]


def log_change(conn, event_id: str, change_type: str, detail: str):
    conn.execute(
        "INSERT INTO change_log (event_id, change_type, detail, occurred_at) VALUES (?,?,?,?)",
        (event_id, change_type, detail, now_iso())
    )


def get_cached_hash(conn, source_url: str):
    cur = conn.execute("SELECT content_hash FROM page_cache WHERE source_url = ?", (source_url,))
    row = cur.fetchone()
    return row["content_hash"] if row else None


def set_cached_hash(conn, source_url: str, content_hash: str):
    ts = now_iso()
    conn.execute(
        """INSERT INTO page_cache (source_url, content_hash, last_fetched_at)
           VALUES (?,?,?)
           ON CONFLICT(source_url) DO UPDATE SET content_hash=excluded.content_hash,
                                                   last_fetched_at=excluded.last_fetched_at""",
        (source_url, content_hash, ts)
    )
