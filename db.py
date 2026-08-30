"""
Database layer for the conference scraper.
SQLite is the source of truth. The xlsx export (export_xlsx.py) reads from this.
"""
import sqlite3
import os
import shutil
import json
import re
import uuid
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
    industry TEXT NOT NULL DEFAULT 'general',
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
    error TEXT,
    profile_id TEXT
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

CREATE TABLE IF NOT EXISTS targeting_profiles (
    profile_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    industries TEXT NOT NULL,
    target_states TEXT,
    event_types TEXT,
    target_audiences TEXT,
    date_range TEXT,
    exclusions TEXT,
    created_at TEXT,
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS event_profile_matches (
    event_id TEXT NOT NULL,
    profile_id TEXT NOT NULL,
    matched_at TEXT NOT NULL,
    PRIMARY KEY (event_id, profile_id),
    FOREIGN KEY (event_id) REFERENCES events(event_id),
    FOREIGN KEY (profile_id) REFERENCES targeting_profiles(profile_id)
);

CREATE INDEX IF NOT EXISTS event_profile_matches_profile_idx
    ON event_profile_matches(profile_id, matched_at);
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
    if "industry" not in columns:
        conn.execute("ALTER TABLE events ADD COLUMN industry TEXT NOT NULL DEFAULT 'general'")
    job_columns = {row["name"] for row in conn.execute("PRAGMA table_info(jobs)")}
    if "profile_id" not in job_columns:
        conn.execute("ALTER TABLE jobs ADD COLUMN profile_id TEXT")
    conn.execute(
        """INSERT OR IGNORE INTO targeting_profiles
           (profile_id, name, industries, target_states, event_types,
            target_audiences, date_range, exclusions, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            "healthcare-saas-northeast",
            "Healthcare SaaS — Northeast U.S.",
            json.dumps(["healthcare"]),
            json.dumps(["NY", "NJ", "MA", "CT", "PA"]),
            json.dumps(["conference", "trade_show"]),
            json.dumps(["hospital executives", "healthcare IT buyers"]),
            "next_12_months",
            None,
            now_iso(),
            now_iso(),
        ),
    )
    # Keep the bundled example profile useful when init_db() opens a database
    # that already contains matching events.
    refresh_profile_matches("healthcare-saas-northeast", conn)
    conn.commit()
    conn.close()


def claim_scan_job(job_id: str, profile_id: str | None = None) -> tuple[dict | None, bool]:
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
            """INSERT INTO jobs
               (job_id, status, started_at, events_found, profile_id)
               VALUES (?, 'running', ?, 0, ?)""",
            (job_id, started_at, profile_id),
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


PROFILE_FIELDS = (
    "industries",
    "target_states",
    "event_types",
    "target_audiences",
    "date_range",
    "exclusions",
)

def _profile_json_value(value, field: str, *, required: bool = False) -> str | None:
    """Normalize profile criteria into stable JSON stored in SQLite TEXT fields."""
    if value is None or value == "":
        if required:
            raise ValueError(f"{field} must contain at least one value")
        return None

    if field == "date_range":
        if isinstance(value, str):
            text = value.strip()
            if text in {"next_3_months", "next_6_months", "next_12_months"}:
                return text
            try:
                value = json.loads(text)
            except json.JSONDecodeError:
                parts = re.split(r"\s+(?:to|through)\s+|\s*\.\.\s*", text, flags=re.IGNORECASE)
                value = {"start": parts[0].strip()}
                if len(parts) > 1 and parts[1].strip():
                    value["end"] = parts[1].strip()
        if not isinstance(value, dict):
            raise ValueError("date_range must be an object with start and/or end")
        value = {str(key): str(item).strip() for key, item in value.items() if item not in (None, "")}
        if not set(value) <= {"start", "end"}:
            raise ValueError("date_range only supports start and end")
        if not value:
            return None
        try:
            parsed = {
                key: datetime.fromisoformat(item).date()
                for key, item in value.items()
            }
        except ValueError as exc:
            raise ValueError("date_range boundaries must be ISO dates") from exc
        if parsed.get("start") and parsed.get("end") and parsed["start"] > parsed["end"]:
            raise ValueError("date_range start must not be after end")
        return json.dumps(value, sort_keys=True, separators=(",", ":"))

    if isinstance(value, str):
        text = value.strip()
        try:
            decoded = json.loads(text) if text[:1] in "[{" else None
        except json.JSONDecodeError as exc:
            raise ValueError(f"{field} must be a JSON list/object or comma-separated text") from exc
        if decoded is not None:
            value = decoded
        else:
            value = re.split(r"[,;\n]", text)

    if isinstance(value, dict):
        normalized = {
            str(key): _profile_items(item)
            for key, item in value.items()
        }
    else:
        normalized = _profile_items(value)
    if required and not normalized:
        raise ValueError(f"{field} must contain at least one value")
    return json.dumps(normalized, sort_keys=True, separators=(",", ":")) if normalized else None


def _profile_items(value) -> list[str]:
    if isinstance(value, (list, tuple, set)):
        items = value
    else:
        items = [value]
    return [clean_text(item) for item in items if clean_text(item)]


def _decode_profile_value(value, field: str):
    if value in (None, ""):
        return None
    try:
        decoded = json.loads(value)
    except (TypeError, json.JSONDecodeError):
        return value
    return decoded


def _profile_from_row(row) -> dict:
    profile = dict(row)
    for field in PROFILE_FIELDS:
        profile[field] = _decode_profile_value(profile.get(field), field)
    return profile


def save_targeting_profile(profile: dict, conn=None) -> dict:
    """Create or update a targeting profile and refresh its event matches."""
    profile_id = clean_text(profile.get("profile_id")) or uuid.uuid4().hex
    name = clean_text(profile.get("name"))
    if not name:
        raise ValueError("name is required")
    industries = _profile_json_value(profile.get("industries"), "industries", required=True)
    values = {
        "profile_id": profile_id,
        "name": name,
        "industries": industries,
        "target_states": _profile_json_value(profile.get("target_states"), "target_states"),
        "event_types": _profile_json_value(profile.get("event_types"), "event_types"),
        "target_audiences": _profile_json_value(profile.get("target_audiences"), "target_audiences"),
        "date_range": _profile_json_value(profile.get("date_range"), "date_range"),
        "exclusions": _profile_json_value(profile.get("exclusions"), "exclusions"),
    }
    owned_conn = conn is None
    conn = conn or get_conn()
    try:
        existing = conn.execute(
            "SELECT created_at FROM targeting_profiles WHERE profile_id = ?",
            (profile_id,),
        ).fetchone()
        created_at = existing["created_at"] if existing and existing["created_at"] else now_iso()
        conn.execute(
            """INSERT INTO targeting_profiles
               (profile_id, name, industries, target_states, event_types,
                target_audiences, date_range, exclusions, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(profile_id) DO UPDATE SET
                 name=excluded.name, industries=excluded.industries,
                 target_states=excluded.target_states, event_types=excluded.event_types,
                 target_audiences=excluded.target_audiences, date_range=excluded.date_range,
                 exclusions=excluded.exclusions, updated_at=excluded.updated_at""",
            (*values.values(), created_at, now_iso()),
        )
        refresh_profile_matches(profile_id, conn)
        if owned_conn:
            conn.commit()
        row = conn.execute(
            "SELECT * FROM targeting_profiles WHERE profile_id = ?", (profile_id,)
        ).fetchone()
        return _profile_from_row(row)
    finally:
        if owned_conn:
            conn.close()


def get_targeting_profile(profile_id: str, conn=None) -> dict | None:
    owned_conn = conn is None
    conn = conn or get_conn()
    try:
        row = conn.execute(
            "SELECT * FROM targeting_profiles WHERE profile_id = ?", (profile_id,)
        ).fetchone()
        return _profile_from_row(row) if row else None
    finally:
        if owned_conn:
            conn.close()


def list_targeting_profiles(conn=None) -> list[dict]:
    owned_conn = conn is None
    conn = conn or get_conn()
    try:
        rows = conn.execute(
            "SELECT * FROM targeting_profiles ORDER BY name COLLATE NOCASE, profile_id"
        ).fetchall()
        return [_profile_from_row(row) for row in rows]
    finally:
        if owned_conn:
            conn.close()


def delete_targeting_profile(profile_id: str) -> bool:
    with get_conn() as conn:
        conn.execute("DELETE FROM event_profile_matches WHERE profile_id = ?", (profile_id,))
        cursor = conn.execute("DELETE FROM targeting_profiles WHERE profile_id = ?", (profile_id,))
        conn.commit()
        return cursor.rowcount > 0


def _profile_terms(profile: dict, field: str) -> list[str]:
    value = profile.get(field)
    if isinstance(value, dict):
        result: list[str] = []
        for item in value.values():
            result.extend(_profile_items(item))
        return result
    return _profile_items(value) if value else []


def _contains_term(text: str, term: str) -> bool:
    normalized_text = " ".join(text.casefold().replace("_", " ").replace("-", " ").split())
    normalized_term = " ".join(str(term).casefold().replace("_", " ").replace("-", " ").split())
    if not normalized_term:
        return False
    if re.fullmatch(r"[a-z0-9]+", normalized_term):
        return bool(re.search(rf"\b{re.escape(normalized_term)}\b", normalized_text))
    return normalized_term in normalized_text


def _event_type_text(event: dict) -> str:
    return " ".join(
        str(event.get(field) or "")
        for field in ("name", "focus_area", "notes", "directory_type")
    )


def _location_matches_state(location: str, state: str) -> bool:
    from event_validation import matches_target_states

    return matches_target_states(location, [state])


def _event_matches_date_range(event: dict, date_range) -> bool:
    if not date_range:
        return True
    from date_utils import parse_event_date

    event_date = parse_event_date(event.get("dates"))
    if event_date is None:
        return False
    if isinstance(date_range, str):
        if date_range in {"next_3_months", "next_6_months", "next_12_months"}:
            from datetime import timedelta

            days = {"next_3_months": 90, "next_6_months": 180, "next_12_months": 365}[date_range]
            today = datetime.now(timezone.utc).date()
            date_range = {
                "start": today.isoformat(),
                "end": (today + timedelta(days=days)).isoformat(),
            }
        else:
            date_range = _decode_profile_value(date_range, "date_range")
    if not isinstance(date_range, dict):
        return False
    for key in ("start", "end"):
        boundary = date_range.get(key)
        if not boundary:
            continue
        try:
            parsed = datetime.fromisoformat(str(boundary).replace("Z", "+00:00")).replace(tzinfo=None)
        except ValueError:
            return False
        if key == "start" and event_date < parsed:
            return False
        if key == "end" and event_date > parsed:
            return False
    return True


def targeting_profile_matches_event(profile: dict, event: dict) -> bool:
    """Return whether an event satisfies all configured profile constraints."""
    searchable = " ".join(
        str(event.get(field) or "")
        for field in ("name", "focus_area", "notes", "est_attendees")
    )

    industries = _profile_terms(profile, "industries")
    if industries:
        event_industry = str(event.get("industry") or "general").casefold()
        if event_industry != "general":
            if not any(event_industry == " ".join(term.casefold().split()) for term in industries):
                return False
        elif not any(_contains_term(searchable, term) for term in industries):
            return False

    states = _profile_terms(profile, "target_states")
    if states:
        location = str(event.get("location") or "")
        if not any(_location_matches_state(location, state) for state in states):
            return False

    event_types = _profile_terms(profile, "event_types")
    if event_types and not any(_contains_term(_event_type_text(event), term) for term in event_types):
        return False

    audiences = _profile_terms(profile, "target_audiences")
    if audiences and not any(_contains_term(searchable, term) for term in audiences):
        return False

    if not _event_matches_date_range(event, profile.get("date_range")):
        return False

    exclusions = profile.get("exclusions")
    if isinstance(exclusions, dict):
        excluded_terms = []
        for value in exclusions.values():
            excluded_terms.extend(_profile_items(value))
    else:
        excluded_terms = _profile_items(exclusions) if exclusions else []
    semantic_exclusions = {
        "academic only": ("academic", "research", "university", "symposium", "call for papers"),
        "consumer only": ("consumer", "public audience", "festival"),
        "virtual only": ("virtual", "online", "webinar"),
        "vendor only": ("vendor", "exhibitor", "supplier"),
    }
    expanded_exclusions = [
        term
        for exclusion in excluded_terms
        for term in semantic_exclusions.get(
            " ".join(exclusion.casefold().replace("_", " ").split()),
            (exclusion,),
        )
    ]
    if any(
        _contains_term(searchable + " " + str(event.get("location") or ""), term)
        for term in expanded_exclusions
    ):
        return False
    return True


def targeting_profile_matches_industry(profile: dict, industry: str | None) -> bool:
    """Return whether a registry source belongs to one of the profile industries."""
    industries = _profile_terms(profile, "industries")
    if not industries:
        return True
    normalized = " ".join(str(industry or "general").casefold().split())
    return any(" ".join(term.casefold().split()) == normalized for term in industries)


def refresh_profile_matches(profile_id: str, conn=None) -> int:
    """Recompute and persist event matches for one profile."""
    owned_conn = conn is None
    conn = conn or get_conn()
    try:
        profile = get_targeting_profile(profile_id, conn)
        if profile is None:
            raise ValueError(f"Unknown targeting profile: {profile_id}")
        conn.execute("DELETE FROM event_profile_matches WHERE profile_id = ?", (profile_id,))
        rows = conn.execute("SELECT * FROM events ORDER BY dates, name").fetchall()
        matched_at = now_iso()
        matches = [
            (row["event_id"], profile_id, matched_at)
            for row in rows
            if targeting_profile_matches_event(profile, dict(row))
        ]
        conn.executemany(
            "INSERT INTO event_profile_matches (event_id, profile_id, matched_at) VALUES (?, ?, ?)",
            matches,
        )
        if owned_conn:
            conn.commit()
        return len(matches)
    finally:
        if owned_conn:
            conn.close()


def list_profile_events(profile_id: str, limit: int = 100, conn=None) -> list[dict]:
    owned_conn = conn is None
    conn = conn or get_conn()
    try:
        safe_limit = max(1, min(int(limit), 1000))
        rows = conn.execute(
            """SELECT e.*, m.matched_at
               FROM event_profile_matches m
               JOIN events e ON e.event_id = m.event_id
               WHERE m.profile_id = ?
               ORDER BY e.dates, e.name LIMIT ?""",
            (profile_id, safe_limit),
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        if owned_conn:
            conn.close()


def count_profile_events(profile_id: str, conn=None) -> int:
    owned_conn = conn is None
    conn = conn or get_conn()
    try:
        return int(conn.execute(
            "SELECT COUNT(*) FROM event_profile_matches WHERE profile_id = ?", (profile_id,)
        ).fetchone()[0])
    finally:
        if owned_conn:
            conn.close()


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
                      "region", "industry", "directory_type", "directory_source_url"]
    region = clean_text(event.get("region")) or "US"
    industry = clean_text(event.get("industry")) or "general"
    directory_type = clean_text(event.get("directory_type")) or "speakers"
    directory_source_url = clean_text(event.get("directory_source_url"))

    if existing is None:
        conn.execute(
            """INSERT INTO events
               (event_id, name, dates, location, focus_area, est_attendees,
                lineup_status, speaker_source_url, event_url, notes, region, industry,
                directory_type, directory_source_url, last_checked_at, last_changed_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (event["event_id"], clean_text(event["name"]), clean_text(event.get("dates")),
             clean_text(event.get("location")), clean_text(event.get("focus_area")),
             clean_text(event.get("est_attendees")), clean_text(event.get("lineup_status")),
             clean_text(event.get("speaker_source_url")), clean_text(event.get("event_url")),
             clean_text(event.get("notes")), region, industry, directory_type, directory_source_url,
             ts, ts)
        )
        log_change(conn, event["event_id"], "event_field_changed", "New event added to tracking")
        return

    changed_fields = []
    for f in tracked_fields:
        old_val = existing[f]
        new_val = {
            "region": region,
            "industry": industry,
            "directory_type": directory_type,
            "directory_source_url": directory_source_url,
        }.get(f, clean_text(event.get(f)))
        if (old_val or "") != (new_val or ""):
            changed_fields.append(f"{f}: '{old_val}' -> '{new_val}'")

    conn.execute(
        """UPDATE events SET name=?, dates=?, location=?, focus_area=?, est_attendees=?,
           lineup_status=?, speaker_source_url=?, event_url=?, notes=?, region=?,
           industry=?, directory_type=?, directory_source_url=?, last_checked_at=?
           WHERE event_id=?""",
        (clean_text(event["name"]), clean_text(event.get("dates")), clean_text(event.get("location")),
         clean_text(event.get("focus_area")), clean_text(event.get("est_attendees")),
         clean_text(event.get("lineup_status")), clean_text(event.get("speaker_source_url")),
         clean_text(event.get("event_url")), clean_text(event.get("notes")), region, industry,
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
