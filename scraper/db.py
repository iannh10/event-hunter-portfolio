"""
Database layer for the conference scraper.
SQLite is the source of truth. The xlsx export (export_xlsx.py) reads from this.
"""
import sqlite3
import os
import shutil
from pathlib import Path
from datetime import datetime, timezone

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = BASE_DIR / "db" / "conferences.db"
DB_PATH = Path(os.getenv("DB_PATH", str(DEFAULT_DB_PATH))).expanduser()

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
    region TEXT NOT NULL DEFAULT 'US', -- US / EMEA / Global
    directory_type TEXT NOT NULL DEFAULT 'speakers',
    directory_source_url TEXT,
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

CREATE TABLE IF NOT EXISTS jobs (
    job_id TEXT PRIMARY KEY,
    status TEXT NOT NULL CHECK (status IN ('running', 'complete', 'failed')),
    started_at TEXT NOT NULL,
    finished_at TEXT,
    events_found INTEGER,
    error TEXT
);

CREATE INDEX IF NOT EXISTS jobs_status_idx ON jobs(status);

CREATE TABLE IF NOT EXISTS oauth_clients (
    client_id TEXT PRIMARY KEY,
    client_secret_hash TEXT,
    client_name TEXT,
    redirect_uris TEXT NOT NULL,
    grant_types TEXT NOT NULL,
    response_types TEXT NOT NULL,
    token_endpoint_auth_method TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS oauth_authorization_codes (
    code_hash TEXT PRIMARY KEY,
    client_id TEXT NOT NULL,
    redirect_uri TEXT NOT NULL,
    scope TEXT NOT NULL,
    code_challenge TEXT NOT NULL,
    code_challenge_method TEXT NOT NULL,
    username TEXT NOT NULL,
    resource TEXT NOT NULL,
    expires_at INTEGER NOT NULL,
    used_at TEXT
);

CREATE INDEX IF NOT EXISTS oauth_codes_expiry_idx
    ON oauth_authorization_codes(expires_at);

CREATE TABLE IF NOT EXISTS oauth_access_tokens (
    token_hash TEXT PRIMARY KEY,
    client_id TEXT NOT NULL,
    username TEXT NOT NULL,
    scope TEXT NOT NULL,
    resource TEXT NOT NULL,
    created_at TEXT NOT NULL,
    expires_at INTEGER NOT NULL,
    revoked_at TEXT
);

CREATE INDEX IF NOT EXISTS oauth_access_tokens_expiry_idx
    ON oauth_access_tokens(expires_at);

CREATE TABLE IF NOT EXISTS oauth_refresh_tokens (
    token_hash TEXT PRIMARY KEY,
    client_id TEXT NOT NULL,
    username TEXT NOT NULL,
    scope TEXT NOT NULL,
    resource TEXT NOT NULL,
    created_at TEXT NOT NULL,
    expires_at INTEGER NOT NULL,
    revoked_at TEXT
);

CREATE INDEX IF NOT EXISTS oauth_refresh_tokens_expiry_idx
    ON oauth_refresh_tokens(expires_at);

CREATE TABLE IF NOT EXISTS exhibitors (
    exhibitor_key TEXT PRIMARY KEY,      -- stable hash of event_id + company name
    event_id TEXT NOT NULL,
    name TEXT NOT NULL,
    category TEXT,
    booth TEXT,
    profile_url TEXT,
    website_url TEXT,
    description TEXT,
    source_url TEXT,
    first_seen_at TEXT,
    last_seen_at TEXT,
    is_active INTEGER DEFAULT 1,
    FOREIGN KEY (event_id) REFERENCES events(event_id)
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
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    if DB_PATH != DEFAULT_DB_PATH and not DB_PATH.exists() and DEFAULT_DB_PATH.exists():
        shutil.copy2(DEFAULT_DB_PATH, DB_PATH)
    conn = get_conn()
    conn.executescript(SCHEMA)
    # The region field was added after the first database build.  Keep the
    # SQLite file upgrade-safe for existing checkouts instead of requiring a
    # manual database rebuild.
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(events)")}
    if "region" not in columns:
        conn.execute("ALTER TABLE events ADD COLUMN region TEXT NOT NULL DEFAULT 'US'")
    if "directory_type" not in columns:
        conn.execute("ALTER TABLE events ADD COLUMN directory_type TEXT NOT NULL DEFAULT 'speakers'")
    if "directory_source_url" not in columns:
        conn.execute("ALTER TABLE events ADD COLUMN directory_source_url TEXT")
    conn.commit()
    conn.close()


def claim_scan_job(job_id: str) -> tuple[dict | None, bool]:
    """Atomically return an existing running job or claim a new job slot."""
    conn = get_conn()
    try:
        conn.execute("BEGIN IMMEDIATE")
        existing = conn.execute(
            "SELECT * FROM jobs WHERE status = 'running' ORDER BY started_at DESC LIMIT 1"
        ).fetchone()
        if existing is not None:
            conn.commit()
            return dict(existing), False
        started_at = now_iso()
        conn.execute(
            "INSERT INTO jobs (job_id, status, started_at, events_found) VALUES (?, 'running', ?, 0)",
            (job_id, started_at),
        )
        conn.commit()
        return dict(conn.execute("SELECT * FROM jobs WHERE job_id = ?", (job_id,)).fetchone()), True
    finally:
        conn.close()


def recover_running_scan_jobs() -> int:
    """Mark jobs interrupted by a process restart as failed and release the guard."""
    with get_conn() as conn:
        cursor = conn.execute(
            """UPDATE jobs
               SET status = 'failed', finished_at = ?,
                   error = COALESCE(error, 'scan interrupted by process restart')
               WHERE status = 'running'""",
            (now_iso(),),
        )
        conn.commit()
        return cursor.rowcount


def get_scan_job(job_id: str) -> dict | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
    return dict(row) if row is not None else None


def finish_scan_job(job_id: str, status: str, events_found: int = 0, error: str | None = None) -> None:
    if status not in {"complete", "failed"}:
        raise ValueError(f"Unsupported terminal job status: {status}")
    with get_conn() as conn:
        conn.execute(
            """UPDATE jobs SET status = ?, finished_at = ?, events_found = ?, error = ?
               WHERE job_id = ?""",
            (status, now_iso(), int(events_found), error, job_id),
        )
        conn.commit()


def clean_text(value):
    """Collapse scraper whitespace and turn empty values into NULL."""
    if value is None:
        return None
    cleaned = " ".join(str(value).split()).strip()
    return cleaned or None


def upsert_event(conn, event: dict):
    """Insert or update an event row. Logs a change if any tracked field differs."""
    cur = conn.execute("SELECT * FROM events WHERE event_id = ?", (event["event_id"],))
    existing = cur.fetchone()
    ts = now_iso()

    tracked_fields = ["dates", "location", "lineup_status", "speaker_source_url", "event_url",
                      "region", "directory_type", "directory_source_url"]
    region = clean_text(event.get("region")) or "US"
    directory_type = clean_text(event.get("directory_type")) or "speakers"
    directory_source_url = clean_text(event.get("directory_source_url"))

    if existing is None:
        conn.execute(
            """INSERT INTO events
               (event_id, name, dates, location, focus_area, est_attendees,
                lineup_status, speaker_source_url, event_url, notes, region,
                directory_type, directory_source_url, last_checked_at, last_changed_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (event["event_id"], clean_text(event["name"]), clean_text(event.get("dates")),
             clean_text(event.get("location")), clean_text(event.get("focus_area")),
             clean_text(event.get("est_attendees")), clean_text(event.get("lineup_status")),
             clean_text(event.get("speaker_source_url")), clean_text(event.get("event_url")),
             clean_text(event.get("notes")), region, directory_type, directory_source_url,
             ts, ts)
        )
        log_change(conn, event["event_id"], "event_field_changed", "New event added to tracking")
        return

    changed_fields = []
    for f in tracked_fields:
        old_val = existing[f]
        new_val = {
            "region": region,
            "directory_type": directory_type,
            "directory_source_url": directory_source_url,
        }.get(f, clean_text(event.get(f)))
        if (old_val or "") != (new_val or ""):
            changed_fields.append(f"{f}: '{old_val}' -> '{new_val}'")

    conn.execute(
        """UPDATE events SET name=?, dates=?, location=?, focus_area=?, est_attendees=?,
           lineup_status=?, speaker_source_url=?, event_url=?, notes=?, region=?,
           directory_type=?, directory_source_url=?, last_checked_at=?
           WHERE event_id=?""",
        (clean_text(event["name"]), clean_text(event.get("dates")), clean_text(event.get("location")),
         clean_text(event.get("focus_area")), clean_text(event.get("est_attendees")),
         clean_text(event.get("lineup_status")), clean_text(event.get("speaker_source_url")),
         clean_text(event.get("event_url")), clean_text(event.get("notes")), region,
         directory_type, directory_source_url, ts,
         event["event_id"])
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
        name = clean_text(sp.get("name"))
        if not name:
            continue
        title = clean_text(sp.get("title"))
        company = clean_text(sp.get("company"))
        session_topic = clean_text(sp.get("session_topic"))
        profile_url = clean_text(sp.get("profile_url"))
        key = speaker_key(event_id, name, session_topic or "")
        seen_keys.add(key)
        cur = conn.execute("SELECT * FROM speakers WHERE speaker_key = ?", (key,))
        existing = cur.fetchone()
        if existing is None:
            conn.execute(
                """INSERT INTO speakers
                   (speaker_key, event_id, name, title, company, session_topic,
                    profile_url, source_url, first_seen_at, last_seen_at, is_active)
                   VALUES (?,?,?,?,?,?,?,?,?,?,1)""",
                (key, event_id, name, title, company, session_topic,
                 profile_url, source_url, ts, ts)
            )
            log_change(conn, event_id, "speaker_added",
                       f"{name} ({company or 'unknown company'})")
        else:
            conn.execute(
                """UPDATE speakers SET title=COALESCE(?, title), company=COALESCE(?, company),
                   session_topic=COALESCE(?, session_topic), profile_url=COALESCE(?, profile_url), source_url=?,
                   last_seen_at=?, is_active=1 WHERE speaker_key=?""",
                (title, company, session_topic, profile_url, source_url, ts, key)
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
    return hashlib.sha256(raw.encode()).hexdigest()


def exhibitor_key(event_id: str, name: str) -> str:
    import hashlib
    raw = f"{event_id}|{name.strip().casefold()}"
    return hashlib.sha256(raw.encode()).hexdigest()


def upsert_exhibitors(conn, event_id: str, exhibitors: list[dict], source_url: str):
    """Reconcile the current exhibitor directory against stored companies."""
    ts = now_iso()
    seen_keys = set()

    for exhibitor in exhibitors:
        name = clean_text(exhibitor.get("name"))
        if not name:
            continue
        category = clean_text(exhibitor.get("category"))
        booth = clean_text(exhibitor.get("booth"))
        profile_url = clean_text(exhibitor.get("profile_url"))
        website_url = clean_text(exhibitor.get("website_url"))
        description = clean_text(exhibitor.get("description"))
        key = exhibitor_key(event_id, name)
        seen_keys.add(key)
        existing = conn.execute(
            "SELECT * FROM exhibitors WHERE exhibitor_key = ?", (key,)
        ).fetchone()
        if existing is None:
            conn.execute(
                """INSERT INTO exhibitors
                   (exhibitor_key, event_id, name, category, booth, profile_url,
                    website_url, description, source_url, first_seen_at, last_seen_at, is_active)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,1)""",
                (key, event_id, name, category, booth, profile_url, website_url,
                 description, source_url, ts, ts)
            )
            log_change(conn, event_id, "exhibitor_added", f"{name} ({booth or 'booth TBD'})")
        else:
            conn.execute(
                """UPDATE exhibitors SET category=COALESCE(?, category), booth=COALESCE(?, booth),
                   profile_url=COALESCE(?, profile_url), website_url=COALESCE(?, website_url),
                   description=COALESCE(?, description), source_url=?, last_seen_at=?, is_active=1
                   WHERE exhibitor_key=?""",
                (category, booth, profile_url, website_url, description, source_url, ts, key)
            )

    rows = conn.execute(
        "SELECT exhibitor_key, name, booth FROM exhibitors WHERE event_id = ? AND is_active = 1",
        (event_id,)
    ).fetchall()
    for row in rows:
        if row["exhibitor_key"] not in seen_keys:
            conn.execute("UPDATE exhibitors SET is_active=0 WHERE exhibitor_key=?", (row["exhibitor_key"],))
            log_change(conn, event_id, "exhibitor_removed",
                       f"{row['name']} ({row['booth'] or 'booth unknown'}) no longer listed")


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
