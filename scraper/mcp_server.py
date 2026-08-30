#!/usr/bin/env python3
"""Local stdio and remote Streamable HTTP MCP bridge for Event Hunter."""

from __future__ import annotations

import base64
import hmac
import hashlib
import html
import json
import logging
import os
import secrets
import sqlite3
import sys
import threading
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import parse_qs, urlencode, urlsplit, urlunsplit


# The MCP entrypoint lives under scraper/, but the project data and canonical
# compatibility modules live at the repository root. Put the root first so
# every tool uses the same database and export code in local and Render runs.
BASE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BASE_DIR.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

DB_PATH = Path(
    os.getenv("DB_PATH", str(PROJECT_ROOT / "db" / "conferences.db"))
).expanduser()
DEFAULT_EXPORT_PATH = Path(
    os.getenv("EXPORT_PATH", str(PROJECT_ROOT / "Event Hunter.xlsx"))
).expanduser()
DEFAULT_DASHBOARD_PATH = Path(
    os.getenv(
        "DASHBOARD_OUTPUT_PATH",
        str(Path(os.getenv("DASHBOARD_OUTPUT_DIR", str(PROJECT_ROOT))) / "dashboard.html"),
    )
).expanduser()
DOWNLOAD_PATH = "/download/workbook"
SCAN_START_PATH = "/scan/start"
SCAN_STATUS_PREFIX = "/scan/status/"
WORKBOOK_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
PORT = int(os.getenv("PORT", "8000"))
MCP_TRANSPORT = os.getenv("MCP_TRANSPORT", "stdio").casefold()
_TABLES = {"events", "speakers", "exhibitors", "change_log", "jobs", "targeting_profiles", "event_profile_matches"}
logger = logging.getLogger("event_hunter.mcp")

OAUTH_SCOPE = "mcp:tools"
OAUTH_OFFLINE_SCOPE = "offline_access"
OAUTH_ALLOWED_SCOPES = {OAUTH_SCOPE, OAUTH_OFFLINE_SCOPE}
OAUTH_AUTH_CODE_TTL = 300
OAUTH_ACCESS_TOKEN_TTL = 3600
OAUTH_REFRESH_TOKEN_TTL = 30 * 24 * 60 * 60


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, default=str)


def _configure_database_module() -> None:
    import db

    db.DB_PATH = DB_PATH


def _connect() -> sqlite3.Connection:
    if not DB_PATH.exists():
        raise FileNotFoundError(f"Database not found: {DB_PATH}")
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def _columns(conn: sqlite3.Connection, table: str) -> set[str]:
    if table not in _TABLES:
        raise ValueError(f"Unsupported table: {table}")
    return {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}


def _active_column(columns: Iterable[str]) -> str | None:
    for candidate in ("active", "is_active"):
        if candidate in columns:
            return candidate
    return None


def _read_table(table: str, limit: int = 100, active_only: bool = True) -> list[dict[str, Any]]:
    """Read a bounded table snapshot without depending on schema migrations."""
    limit = max(1, min(int(limit), 5000))
    with _connect() as conn:
        columns = _columns(conn, table)
        active_column = _active_column(columns)
        where = f" WHERE {active_column} = 1" if active_only and active_column else ""
        rows = conn.execute(
            f"SELECT * FROM {table}{where} ORDER BY rowid DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [dict(row) for row in rows]


def list_events(limit: int = 100, active_only: bool = True, profile_id: str | None = None) -> str:
    if profile_id:
        _configure_database_module()
        import db

        db.init_db()
        if db.get_targeting_profile(profile_id) is None:
            return _json({"profile_id": profile_id, "status": "not_found", "events": []})
        return _json({"profile_id": profile_id, "events": db.list_profile_events(profile_id, limit)})
    return _json({"events": _read_table("events", limit, active_only)})


def list_candidates(limit: int = 100) -> str:
    """List likely discovery stubs that still need a source or adapter."""
    events = _read_table("events", 5000, active_only=True)
    candidates = [
        event
        for event in events
        if not event.get("speaker_source_url")
        and not event.get("directory_source_url")
    ]
    return _json({"candidates": candidates[: max(1, min(int(limit), 5000))]})


def list_speakers(limit: int = 100, active_only: bool = True) -> str:
    return _json({"speakers": _read_table("speakers", limit, active_only)})


def list_exhibitors(limit: int = 100, active_only: bool = True) -> str:
    return _json({"exhibitors": _read_table("exhibitors", limit, active_only)})


def create_targeting_profile(
    name: str,
    industries: Any,
    target_states: Any = None,
    event_types: Any = None,
    target_audiences: Any = None,
    date_range: Any = "next_12_months",
    exclusions: Any = None,
    profile_id: str | None = None,
) -> str:
    """Create a targeting profile and return its profile ID."""
    _configure_database_module()
    import db

    db.init_db()
    profile = db.save_targeting_profile({
        "profile_id": profile_id,
        "name": name,
        "industries": industries,
        "target_states": target_states,
        "event_types": event_types,
        "target_audiences": target_audiences,
        "date_range": date_range,
        "exclusions": exclusions,
    })
    return profile["profile_id"]


def update_targeting_profile(
    profile_id: str,
    name: str | None = None,
    industries: Any = None,
    target_states: Any = None,
    event_types: Any = None,
    target_audiences: Any = None,
    date_range: Any = None,
    exclusions: Any = None,
) -> str:
    """Update a saved profile while preserving fields not supplied."""
    _configure_database_module()
    import db

    db.init_db()
    existing = db.get_targeting_profile(profile_id)
    if existing is None:
        return _json({"profile_id": profile_id, "status": "not_found"})
    values = {
        "profile_id": profile_id,
        "name": name if name is not None else existing["name"],
        "industries": industries if industries is not None else existing["industries"],
        "target_states": target_states if target_states is not None else existing["target_states"],
        "event_types": event_types if event_types is not None else existing["event_types"],
        "target_audiences": target_audiences if target_audiences is not None else existing["target_audiences"],
        "date_range": date_range if date_range is not None else existing["date_range"],
        "exclusions": exclusions if exclusions is not None else existing["exclusions"],
    }
    profile = db.save_targeting_profile(values)
    profile["match_count"] = db.count_profile_events(profile_id)
    return _json({"profile": profile})


def list_targeting_profiles() -> str:
    """List saved targeting profiles with their current match counts."""
    _configure_database_module()
    import db

    db.init_db()
    profiles = db.list_targeting_profiles()
    for profile in profiles:
        profile["match_count"] = db.count_profile_events(profile["profile_id"])
    return _json({"profiles": profiles})


def get_targeting_profile(profile_id: str) -> str:
    """Return one saved targeting profile and its current event matches."""
    _configure_database_module()
    import db

    db.init_db()
    profile = db.get_targeting_profile(profile_id)
    if profile is None:
        return _json({"profile_id": profile_id, "status": "not_found"})
    profile["match_count"] = db.count_profile_events(profile_id)
    return _json({"profile": profile, "events": db.list_profile_events(profile_id)})


def delete_targeting_profile(profile_id: str) -> str:
    """Delete one saved profile and its persisted event matches."""
    _configure_database_module()
    import db

    db.init_db()
    return _json({"profile_id": profile_id, "deleted": db.delete_targeting_profile(profile_id)})


def list_profile_events(profile_id: str, limit: int = 100) -> str:
    """Return events currently matched to a targeting profile."""
    _configure_database_module()
    import db

    db.init_db()
    if db.get_targeting_profile(profile_id) is None:
        return _json({"profile_id": profile_id, "status": "not_found", "events": []})
    return _json({"profile_id": profile_id, "events": db.list_profile_events(profile_id, limit)})


def recent_changes(limit: int = 100) -> str:
    return _json({"changes": _read_table("change_log", limit, active_only=False)})


def database_status() -> str:
    """Return row counts and database location for a quick health check."""
    _configure_database_module()
    import db

    db.init_db()
    with _connect() as conn:
        result: dict[str, Any] = {"database": str(DB_PATH)}
        for table in (
            "events", "speakers", "exhibitors", "change_log", "page_cache", "jobs",
            "targeting_profiles", "event_profile_matches",
        ):
            exists = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                (table,),
            ).fetchone()
            if exists:
                result[table] = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    return _json(result)


def _event_count(profile_id: str | None = None) -> int:
    with _connect() as conn:
        if profile_id:
            return int(conn.execute(
                "SELECT COUNT(*) FROM event_profile_matches WHERE profile_id = ?",
                (profile_id,),
            ).fetchone()[0])
        return int(conn.execute("SELECT COUNT(*) FROM events").fetchone()[0])


def _dashboard_path() -> Path:
    import generate_dashboard

    generate_dashboard.DB_PATH = DB_PATH
    generate_dashboard.DEFAULT_OUTPUT_PATH = DEFAULT_DASHBOARD_PATH
    return generate_dashboard.generate_dashboard(DEFAULT_DASHBOARD_PATH)


def _allowed_output_path(output_path: str | None, default: Path) -> Path:
    requested = Path(output_path).expanduser() if output_path else default
    if not requested.is_absolute():
        requested = PROJECT_ROOT / requested
    requested = requested.resolve()
    if output_path:
        allowed_roots = {PROJECT_ROOT.resolve(), DB_PATH.parent.resolve()}
        if not any(requested == root or root in requested.parents for root in allowed_roots):
            raise ValueError("output_path must stay inside the project or configured database directory")
    return requested


def _refresh_artifacts(output_path: str | None = None) -> dict[str, str]:
    """Write the workbook and matching dashboard from the same SQLite state."""
    import export_xlsx

    workbook_path = _allowed_output_path(output_path, DEFAULT_EXPORT_PATH)
    export_xlsx.export(str(workbook_path))
    dashboard_path = _dashboard_path()
    return {
        "workbook_path": str(workbook_path),
        "dashboard_path": str(dashboard_path),
    }


def _scan_worker(job_id: str, with_aggregators: bool) -> None:
    """Run a scrape outside the MCP request and persist its terminal state."""
    _configure_database_module()
    import db

    try:
        db.init_db()
        import run

        job = db.get_scan_job(job_id) or {}
        profile_id = job.get("profile_id")
        summary: dict[str, Any] = {"refresh": run.run_once(profile_id=profile_id)}
        if with_aggregators:
            summary["discovery"] = run.run_aggregators(profile_id=profile_id)
        if profile_id:
            summary["profile_id"] = profile_id
            summary["profile_matches"] = db.refresh_profile_matches(profile_id)
        artifacts = _refresh_artifacts()
        db.finish_scan_job(job_id, "complete", _event_count(profile_id))
        logger.info("Scan %s completed: %s", job_id, _json({"summary": summary, **artifacts}))
    except Exception as exc:  # pragma: no cover - exercised by worker failure tests
        error = str(exc) or type(exc).__name__
        logger.exception("Scan %s failed", job_id)
        try:
            profile_id = (db.get_scan_job(job_id) or {}).get("profile_id")
            db.finish_scan_job(job_id, "failed", _event_count(profile_id) if DB_PATH.exists() else 0, error)
        except Exception:
            logger.exception("Could not persist failure for scan %s", job_id)


def start_scan(with_aggregators: bool = False, profile_id: str | None = None) -> str:
    """Start a background scrape and return its persistent job record."""
    _configure_database_module()
    import db

    db.init_db()
    if profile_id and db.get_targeting_profile(profile_id) is None:
        return _json({"status": "not_found", "profile_id": profile_id})
    requested_job_id = uuid.uuid4().hex
    job, created = db.claim_scan_job(requested_job_id, profile_id)
    if not created:
        return _json({"job_id": job["job_id"], "status": job["status"]})

    worker = threading.Thread(
        target=_scan_worker,
        args=(requested_job_id, bool(with_aggregators)),
        name=f"event-hunter-scan-{requested_job_id[:8]}",
        daemon=True,
    )
    worker.start()
    payload = {"job_id": requested_job_id, "status": "running"}
    if profile_id:
        payload["profile_id"] = profile_id
    return _json(payload)


def get_scan_status(job_id: str) -> str:
    """Return the full persistent status row for a scan job."""
    _configure_database_module()
    import db

    db.init_db()
    job = db.get_scan_job(job_id)
    if job is None:
        return _json({"job_id": job_id, "status": "not_found"})
    return _json(job)


def get_dashboard_url() -> str:
    """Return the hosted dashboard URL configured for this deployment."""
    return os.getenv("DASHBOARD_URL", "")


def export_workbook(output_path: str | None = None) -> str:
    """Export the current database view to an XLSX workbook."""
    return _json(_refresh_artifacts(output_path))


def _download_credentials() -> tuple[str, str]:
    """Return browser-download credentials, defaulting to the MCP OAuth login."""
    username = os.getenv("MCP_DOWNLOAD_USERNAME", "").strip() or os.getenv(
        "MCP_OAUTH_USERNAME", ""
    ).strip()
    password = os.getenv("MCP_DOWNLOAD_PASSWORD", "") or os.getenv("MCP_OAUTH_PASSWORD", "")
    return username, password


def _basic_auth_is_valid(scope: dict) -> bool:
    """Validate Basic Auth for the browser-facing workbook download route."""
    expected_username, expected_password = _download_credentials()
    if not expected_username or not expected_password:
        return False

    headers = {key.lower(): value for key, value in scope.get("headers", [])}
    authorization = headers.get(b"authorization", b"").decode("latin-1")
    if not authorization.lower().startswith("basic "):
        return False
    try:
        decoded = base64.b64decode(authorization[6:].strip(), validate=True).decode("utf-8")
        username, password = decoded.split(":", 1)
    except (ValueError, UnicodeDecodeError):
        return False
    return hmac.compare_digest(username, expected_username) and hmac.compare_digest(
        password, expected_password
    )


def _mcp_public_url() -> str:
    """Return the public origin used in OAuth discovery documents."""
    configured = os.getenv("MCP_PUBLIC_URL", "").strip().rstrip("/")
    if configured:
        return configured

    dashboard_url = os.getenv("DASHBOARD_URL", "").strip()
    parsed = urlsplit(dashboard_url)
    if parsed.scheme and parsed.netloc:
        path = parsed.path
        if path.endswith("/dashboard.html"):
            path = path[: -len("/dashboard.html")]
        return urlunsplit((parsed.scheme, parsed.netloc, path.rstrip("/"), "", "")).rstrip("/")

    return f"http://localhost:{PORT}"


def _mcp_resource_url() -> str:
    return f"{_mcp_public_url()}/mcp"


def _protected_resource_metadata_url() -> str:
    return f"{_mcp_public_url()}/.well-known/oauth-protected-resource/mcp"


def _oauth_now() -> int:
    return int(time.time())


def _oauth_hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _pkce_challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def _oauth_scopes(value: str | None) -> list[str]:
    requested = value.split() if value else [OAUTH_SCOPE]
    return list(dict.fromkeys(requested))


def _oauth_scope_is_valid(value: str | None) -> bool:
    return bool(value) and set(_oauth_scopes(value)).issubset(OAUTH_ALLOWED_SCOPES)


def _oauth_client(client_id: str) -> dict[str, Any] | None:
    _configure_database_module()
    import db

    db.init_db()
    with _connect() as conn:
        row = conn.execute(
            "SELECT * FROM oauth_clients WHERE client_id = ?", (client_id,)
        ).fetchone()
    if row is None:
        return None
    client = dict(row)
    try:
        client["redirect_uris"] = json.loads(client["redirect_uris"])
        client["grant_types"] = json.loads(client["grant_types"])
        client["response_types"] = json.loads(client["response_types"])
    except (TypeError, json.JSONDecodeError):
        return None
    return client


def _redirect_uri_matches(requested: str, registered_uris: Iterable[str]) -> bool:
    """Match exact web redirects and port-agnostic Claude Code loopback redirects."""
    requested_parts = urlsplit(requested)
    if requested_parts.fragment or not requested_parts.scheme or not requested_parts.netloc:
        return False

    for registered in registered_uris:
        if requested == registered:
            return True
        registered_parts = urlsplit(str(registered))
        if (
            requested_parts.scheme == registered_parts.scheme == "http"
            and requested_parts.hostname in {"localhost", "127.0.0.1"}
            and requested_parts.hostname == registered_parts.hostname
            and requested_parts.path == registered_parts.path
            and requested_parts.query == registered_parts.query
        ):
            # Claude Code uses an ephemeral loopback port.  The registration
            # contains the same loopback path without that runtime port.
            return True
    return False


def _oauth_authorization_server_metadata() -> dict[str, Any]:
    issuer = _mcp_public_url()
    return {
        "issuer": issuer,
        "authorization_endpoint": f"{issuer}/oauth/authorize",
        "token_endpoint": f"{issuer}/oauth/token",
        "registration_endpoint": f"{issuer}/oauth/register",
        "scopes_supported": [OAUTH_SCOPE, OAUTH_OFFLINE_SCOPE],
        "response_types_supported": ["code"],
        "grant_types_supported": ["authorization_code", "refresh_token"],
        "token_endpoint_auth_methods_supported": [
            "none",
            "client_secret_post",
            "client_secret_basic",
        ],
        "code_challenge_methods_supported": ["S256"],
    }


def _oauth_protected_resource_metadata() -> dict[str, Any]:
    return {
        "resource": _mcp_resource_url(),
        "authorization_servers": [_mcp_public_url()],
        "bearer_methods_supported": ["header"],
        "scopes_supported": [OAUTH_SCOPE],
    }


async def _send_asgi_response(
    send: Any,
    status: int,
    body: bytes,
    content_type: str = "application/json",
    extra_headers: Iterable[tuple[bytes, bytes]] = (),
) -> None:
    headers = [
        (b"content-type", content_type.encode("ascii")),
        (b"cache-control", b"no-store"),
        (b"content-length", str(len(body)).encode("ascii")),
        *extra_headers,
    ]
    await send({"type": "http.response.start", "status": status, "headers": headers})
    await send({"type": "http.response.body", "body": body})


async def _send_json_response(send: Any, status: int, payload: dict[str, Any]) -> None:
    await _send_asgi_response(send, status, _json(payload).encode("utf-8"))


def _oauth_error_payload(error: str, description: str) -> dict[str, str]:
    return {"error": error, "error_description": description}


async def _send_oauth_error(send: Any, status: int, error: str, description: str) -> None:
    await _send_json_response(send, status, _oauth_error_payload(error, description))


async def _read_body(receive: Any) -> bytes:
    chunks: list[bytes] = []
    while True:
        message = await receive()
        if message.get("type") != "http.request":
            continue
        chunks.append(message.get("body", b""))
        if not message.get("more_body", False):
            return b"".join(chunks)


def _scope_params(scope: dict[str, Any]) -> dict[str, str]:
    raw = scope.get("query_string", b"").decode("utf-8", "replace")
    return {key: values[-1] for key, values in parse_qs(raw, keep_blank_values=True).items()}


def _form_params(body: bytes) -> dict[str, str]:
    raw = body.decode("utf-8", "replace")
    return {key: values[-1] for key, values in parse_qs(raw, keep_blank_values=True).items()}


def _request_headers(scope: dict[str, Any]) -> dict[bytes, bytes]:
    return {key.lower(): value for key, value in scope.get("headers", [])}


def _client_credentials(scope: dict[str, Any], params: dict[str, str]) -> tuple[str | None, str | None]:
    headers = _request_headers(scope)
    authorization = headers.get(b"authorization", b"").decode("latin-1")
    if authorization.startswith("Basic "):
        try:
            decoded = base64.b64decode(authorization[6:], validate=True).decode("utf-8")
            client_id, client_secret = decoded.split(":", 1)
            return client_id, client_secret
        except (ValueError, UnicodeDecodeError, base64.binascii.Error):
            return None, None
    return params.get("client_id"), params.get("client_secret")


def _oauth_client_auth_valid(
    client: dict[str, Any], client_id: str | None, client_secret: str | None
) -> bool:
    if not client_id or client_id != client.get("client_id"):
        return False
    auth_method = client.get("token_endpoint_auth_method", "none")
    if auth_method == "none":
        return client_secret in (None, "")
    secret_hash = client.get("client_secret_hash")
    return bool(secret_hash and client_secret and hmac.compare_digest(secret_hash, _oauth_hash(client_secret)))


def _oauth_login_is_valid(username: str, password: str) -> bool:
    configured_username = os.getenv("MCP_OAUTH_USERNAME", "event-hunter")
    configured_password = os.getenv("MCP_OAUTH_PASSWORD", "")
    return bool(configured_password) and hmac.compare_digest(username, configured_username) and hmac.compare_digest(
        password, configured_password
    )


def _authorization_form(params: dict[str, str], error: str = "") -> str:
    hidden = "".join(
        f'<input type="hidden" name="{html.escape(key)}" value="{html.escape(value)}">'
        for key, value in params.items()
        if key not in {"username", "password", "consent"}
    )
    error_html = f'<p class="error">{html.escape(error)}</p>' if error else ""
    client_name = html.escape(params.get("client_name", "Event Hunter"))
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Sign in to Event Hunter</title>
<style>body{{font-family:system-ui,sans-serif;max-width: thirtyrem;margin:4rem auto;padding:0 1.5rem;color:#1f2937}}
main{{max-width: thirtyrem;border:1px solid #d1d5db;border-radius:12px;padding:2rem}}
label{{display:block;margin:1rem 0 .35rem;font-weight:600}} input{{box-sizing:border-box;width:100%;padding:.7rem;border:1px solid #9ca3af;border-radius:6px;font-size:1rem}}
button{{margin-top:1.5rem;padding:.7rem 1rem;border:0;border-radius:6px;background:#2f855a;color:white;font-weight:700;cursor:pointer}}
.error{{color:#b91c1c;background:#fef2f2;padding:.7rem;border-radius:6px}}</style></head>
<body><main><h1>Sign in to Event Hunter</h1><p>{client_name} is requesting access to the Event Hunter conference tools.</p>{error_html}
<form method="post" action="/oauth/authorize">{hidden}
<label for="username">Username</label><input id="username" name="username" autocomplete="username" required>
<label for="password">Password</label><input id="password" name="password" type="password" autocomplete="current-password" required>
<button type="submit" name="consent" value="allow">Allow access</button></form></main></body></html>"""


def _oauth_row_token_valid(table: str, token: str, now: int | None = None) -> bool:
    if table not in {"oauth_access_tokens", "oauth_refresh_tokens"}:
        raise ValueError("unsupported OAuth token table")
    _configure_database_module()
    import db

    try:
        db.init_db()
        with _connect() as conn:
            row = conn.execute(
                f"SELECT expires_at, revoked_at FROM {table} WHERE token_hash = ?",
                (_oauth_hash(token),),
            ).fetchone()
    except (OSError, sqlite3.Error):
        return False
    return row is not None and not row["revoked_at"] and int(row["expires_at"]) > (now or _oauth_now())


class OAuthMiddleware:
    """MCP OAuth authorization server and discovery endpoints.

    This intentionally keeps OAuth state in SQLite.  It supports Claude's
    Dynamic Client Registration, authorization-code + S256 PKCE, and refresh
    token flow while retaining the existing static bearer-token path.
    """

    WELL_KNOWN_RESOURCE_PATHS = {
        "/.well-known/oauth-protected-resource",
        "/.well-known/oauth-protected-resource/mcp",
    }

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        method = scope.get("method", "GET")
        if path in self.WELL_KNOWN_RESOURCE_PATHS and method == "GET":
            await _send_json_response(send, 200, _oauth_protected_resource_metadata())
            return
        if path == "/.well-known/oauth-authorization-server" and method == "GET":
            await _send_json_response(send, 200, _oauth_authorization_server_metadata())
            return
        if path == "/oauth/register":
            await self._register(scope, receive, send)
            return
        if path == "/oauth/authorize":
            await self._authorize(scope, receive, send)
            return
        if path == "/oauth/token":
            await self._token(scope, receive, send)
            return
        await self.app(scope, receive, send)

    async def _register(self, scope: dict, receive: Any, send: Any) -> None:
        if scope.get("method") != "POST":
            await _send_oauth_error(send, 405, "invalid_request", "Use POST for client registration")
            return
        try:
            payload = json.loads((await _read_body(receive)).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            await _send_oauth_error(send, 400, "invalid_client_metadata", "Registration body must be JSON")
            return

        redirect_uris = payload.get("redirect_uris")
        if not isinstance(redirect_uris, list) or not redirect_uris or not all(
            isinstance(uri, str) and _redirect_uri_matches(uri, [uri]) for uri in redirect_uris
        ):
            await _send_oauth_error(send, 400, "invalid_client_metadata", "redirect_uris must contain valid URIs")
            return

        grant_types = payload.get("grant_types") or ["authorization_code"]
        response_types = payload.get("response_types") or ["code"]
        token_auth_method = payload.get("token_endpoint_auth_method") or "none"
        if set(grant_types) - {"authorization_code", "refresh_token"}:
            await _send_oauth_error(send, 400, "invalid_client_metadata", "Unsupported grant type")
            return
        if set(response_types) - {"code"} or token_auth_method not in {
            "none",
            "client_secret_post",
            "client_secret_basic",
        }:
            await _send_oauth_error(send, 400, "invalid_client_metadata", "Unsupported client metadata")
            return

        client_id = f"ehc_{secrets.token_urlsafe(24)}"
        client_secret = None if token_auth_method == "none" else secrets.token_urlsafe(32)
        _configure_database_module()
        import db

        db.init_db()
        with _connect() as conn:
            conn.execute(
                """INSERT INTO oauth_clients
                   (client_id, client_secret_hash, client_name, redirect_uris,
                    grant_types, response_types, token_endpoint_auth_method, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    client_id,
                    _oauth_hash(client_secret) if client_secret else None,
                    str(payload.get("client_name") or "Event Hunter"),
                    json.dumps(redirect_uris),
                    json.dumps(grant_types),
                    json.dumps(response_types),
                    token_auth_method,
                    _oauth_now(),
                ),
            )
            conn.commit()

        response: dict[str, Any] = {
            "client_id": client_id,
            "client_id_issued_at": _oauth_now(),
            "redirect_uris": redirect_uris,
            "grant_types": grant_types,
            "response_types": response_types,
            "token_endpoint_auth_method": token_auth_method,
        }
        if client_secret:
            response["client_secret"] = client_secret
            response["client_secret_expires_at"] = 0
        await _send_json_response(send, 201, response)

    async def _authorize(self, scope: dict, receive: Any, send: Any) -> None:
        if scope.get("method") == "GET":
            params = _scope_params(scope)
        elif scope.get("method") == "POST":
            params = _form_params(await _read_body(receive))
        else:
            await _send_oauth_error(send, 405, "invalid_request", "Use GET or POST for authorization")
            return

        client_id = params.get("client_id", "")
        client = _oauth_client(client_id)
        redirect_uri = params.get("redirect_uri", "")
        if client is None or not _redirect_uri_matches(redirect_uri, client["redirect_uris"]):
            await _send_oauth_error(send, 400, "invalid_request", "Unknown client or redirect URI")
            return

        if params.get("response_type") != "code":
            await self._redirect_or_error(send, redirect_uri, params, "unsupported_response_type", "Use response_type=code")
            return
        if params.get("code_challenge_method") != "S256" or not params.get("code_challenge"):
            await self._redirect_or_error(send, redirect_uri, params, "invalid_request", "S256 PKCE is required")
            return
        requested_scope = " ".join(_oauth_scopes(params.get("scope")))
        if not _oauth_scope_is_valid(requested_scope):
            await self._redirect_or_error(send, redirect_uri, params, "invalid_scope", "Unsupported scope")
            return
        resource = params.get("resource") or _mcp_resource_url()
        if resource != _mcp_resource_url():
            await self._redirect_or_error(send, redirect_uri, params, "invalid_target", "Unknown protected resource")
            return

        if scope.get("method") == "GET":
            params["scope"] = requested_scope
            params["client_name"] = client.get("client_name") or "Event Hunter"
            page = _authorization_form(params)
            await _send_asgi_response(send, 200, page.encode("utf-8"), "text/html; charset=utf-8")
            return

        if params.get("consent") != "allow":
            await self._redirect_or_error(send, redirect_uri, params, "access_denied", "Authorization was denied")
            return
        if not _oauth_login_is_valid(params.get("username", ""), params.get("password", "")):
            page = _authorization_form(params, "The username or password was incorrect.")
            await _send_asgi_response(send, 401, page.encode("utf-8"), "text/html; charset=utf-8")
            return

        code = secrets.token_urlsafe(32)
        with _connect() as conn:
            conn.execute(
                """INSERT INTO oauth_authorization_codes
                   (code_hash, client_id, redirect_uri, scope, code_challenge,
                    code_challenge_method, username, resource, expires_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    _oauth_hash(code),
                    client_id,
                    redirect_uri,
                    requested_scope,
                    params["code_challenge"],
                    "S256",
                    params["username"],
                    resource,
                    _oauth_now() + OAUTH_AUTH_CODE_TTL,
                ),
            )
            conn.commit()

        redirect_params = {"code": code}
        if params.get("state"):
            redirect_params["state"] = params["state"]
        location = f"{redirect_uri}{'&' if '?' in redirect_uri else '?'}{urlencode(redirect_params)}"
        await _send_asgi_response(
            send,
            302,
            b"",
            "text/plain; charset=utf-8",
            [(b"location", location.encode("utf-8"))],
        )

    async def _redirect_or_error(
        self, send: Any, redirect_uri: str, params: dict[str, str], error: str, description: str
    ) -> None:
        redirect_params = {"error": error}
        if description:
            redirect_params["error_description"] = description
        if params.get("state"):
            redirect_params["state"] = params["state"]
        location = f"{redirect_uri}{'&' if '?' in redirect_uri else '?'}{urlencode(redirect_params)}"
        await _send_asgi_response(
            send,
            302,
            b"",
            "text/plain; charset=utf-8",
            [(b"location", location.encode("utf-8"))],
        )

    async def _token(self, scope: dict, receive: Any, send: Any) -> None:
        if scope.get("method") != "POST":
            await _send_oauth_error(send, 405, "invalid_request", "Use POST for token exchange")
            return
        params = _form_params(await _read_body(receive))
        client_id, client_secret = _client_credentials(scope, params)
        client = _oauth_client(client_id or "")
        if client is None or not _oauth_client_auth_valid(client, client_id, client_secret):
            await _send_oauth_error(send, 401, "invalid_client", "Client authentication failed")
            return

        grant_type = params.get("grant_type")
        if grant_type == "authorization_code":
            await self._exchange_code(client, params, send)
            return
        if grant_type == "refresh_token":
            await self._refresh_token(client, params, send)
            return
        await _send_oauth_error(send, 400, "unsupported_grant_type", "Unsupported grant type")

    async def _exchange_code(self, client: dict[str, Any], params: dict[str, str], send: Any) -> None:
        code = params.get("code", "")
        verifier = params.get("code_verifier", "")
        redirect_uri = params.get("redirect_uri", "")
        if not code or not verifier or not redirect_uri:
            await _send_oauth_error(send, 400, "invalid_grant", "Missing authorization code parameters")
            return

        _configure_database_module()
        import db

        db.init_db()
        with _connect() as conn:
            row = conn.execute(
                "SELECT * FROM oauth_authorization_codes WHERE code_hash = ?",
                (_oauth_hash(code),),
            ).fetchone()
            if row is None or row["used_at"] or int(row["expires_at"]) <= _oauth_now():
                await _send_oauth_error(send, 400, "invalid_grant", "Authorization code is invalid or expired")
                return
            if row["client_id"] != client["client_id"] or not _redirect_uri_matches(
                redirect_uri, [row["redirect_uri"]]
            ):
                await _send_oauth_error(send, 400, "invalid_grant", "Authorization code does not match client")
                return
            if not hmac.compare_digest(row["code_challenge"], _pkce_challenge(verifier)):
                await _send_oauth_error(send, 400, "invalid_grant", "PKCE verification failed")
                return
            conn.execute(
                "UPDATE oauth_authorization_codes SET used_at = ? WHERE code_hash = ?",
                (db.now_iso(), _oauth_hash(code)),
            )
            token_response = self._issue_tokens(conn, client, row["username"], row["scope"], row["resource"])
            conn.commit()
        await _send_json_response(send, 200, token_response)

    async def _refresh_token(self, client: dict[str, Any], params: dict[str, str], send: Any) -> None:
        refresh_token = params.get("refresh_token", "")
        if not refresh_token:
            await _send_oauth_error(send, 400, "invalid_grant", "Missing refresh token")
            return
        _configure_database_module()
        import db

        db.init_db()
        with _connect() as conn:
            row = conn.execute(
                "SELECT * FROM oauth_refresh_tokens WHERE token_hash = ?",
                (_oauth_hash(refresh_token),),
            ).fetchone()
            if row is None or row["revoked_at"] or int(row["expires_at"]) <= _oauth_now():
                await _send_oauth_error(send, 400, "invalid_grant", "Refresh token is invalid or expired")
                return
            if row["client_id"] != client["client_id"]:
                await _send_oauth_error(send, 400, "invalid_grant", "Refresh token does not match client")
                return
            conn.execute(
                "UPDATE oauth_refresh_tokens SET revoked_at = ? WHERE token_hash = ?",
                (db.now_iso(), _oauth_hash(refresh_token)),
            )
            token_response = self._issue_tokens(conn, client, row["username"], row["scope"], row["resource"])
            conn.commit()
        await _send_json_response(send, 200, token_response)

    @staticmethod
    def _issue_tokens(
        conn: sqlite3.Connection,
        client: dict[str, Any],
        username: str,
        scope: str,
        resource: str,
    ) -> dict[str, Any]:
        now = _oauth_now()
        access_token = secrets.token_urlsafe(48)
        conn.execute(
            """INSERT INTO oauth_access_tokens
               (token_hash, client_id, username, scope, resource, created_at, expires_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                _oauth_hash(access_token),
                client["client_id"],
                username,
                scope,
                resource,
                now,
                now + OAUTH_ACCESS_TOKEN_TTL,
            ),
        )
        response: dict[str, Any] = {
            "access_token": access_token,
            "token_type": "Bearer",
            "expires_in": OAUTH_ACCESS_TOKEN_TTL,
            "scope": scope,
        }
        if OAUTH_OFFLINE_SCOPE in scope.split():
            refresh_token = secrets.token_urlsafe(48)
            conn.execute(
                """INSERT INTO oauth_refresh_tokens
                   (token_hash, client_id, username, scope, resource, created_at, expires_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (
                    _oauth_hash(refresh_token),
                    client["client_id"],
                    username,
                    scope,
                    resource,
                    now,
                    now + OAUTH_REFRESH_TOKEN_TTL,
                ),
            )
            response["refresh_token"] = refresh_token
        return response


class BearerTokenMiddleware:
    """Small ASGI middleware for the remote MCP endpoint."""

    def __init__(self, app: Any, expected_token: str | None = None) -> None:
        self.app = app
        self.expected_token = os.getenv("MCP_TOKEN", "") if expected_token is None else expected_token

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = {key.lower(): value for key, value in scope.get("headers", [])}
        authorization = headers.get(b"authorization", b"").decode("latin-1")
        token = authorization[7:].strip() if authorization.lower().startswith("bearer ") else ""
        static_valid = bool(self.expected_token) and bool(token) and hmac.compare_digest(
            token, self.expected_token
        )
        oauth_valid = bool(token) and _oauth_row_token_valid("oauth_access_tokens", token)
        valid = static_valid or oauth_valid
        if not valid:
            body = b'{"error":"invalid_token","error_description":"Authentication required"}'
            await send(
                {
                    "type": "http.response.start",
                    "status": 401,
                    "headers": [
                        (b"content-type", b"application/json"),
                        (
                            b"www-authenticate",
                            (
                                f'Bearer error="invalid_token", '
                                f'resource_metadata="{_protected_resource_metadata_url()}", '
                                f'scope="{OAUTH_SCOPE}"'
                            ).encode("utf-8"),
                        ),
                        (b"content-length", str(len(body)).encode("ascii")),
                    ],
                }
            )
            await send({"type": "http.response.body", "body": body})
            return
        await self.app(scope, receive, send)


class DashboardMiddleware:
    """Serve the dashboard and authenticated workbook without exposing MCP."""

    def __init__(self, app: Any, dashboard_path: Path) -> None:
        self.app = app
        self.dashboard_path = dashboard_path

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        if path == DOWNLOAD_PATH:
            await self._serve_workbook(scope, receive, send)
            return

        if path == SCAN_START_PATH:
            await self._start_scan(scope, send)
            return

        if path.startswith(SCAN_STATUS_PREFIX):
            await self._serve_scan_status(scope, send, path[len(SCAN_STATUS_PREFIX):])
            return

        if path != "/dashboard.html":
            await self.app(scope, receive, send)
            return

        if scope.get("method") not in {"GET", "HEAD"}:
            body = b"Method Not Allowed"
            await send(
                {
                    "type": "http.response.start",
                    "status": 405,
                    "headers": [
                        (b"content-type", b"text/plain; charset=utf-8"),
                        (b"allow", b"GET, HEAD"),
                        (b"content-length", str(len(body)).encode("ascii")),
                    ],
                }
            )
            await send({"type": "http.response.body", "body": body})
            return

        dashboard_path = self.dashboard_path
        if not dashboard_path.exists():
            try:
                dashboard_path = _dashboard_path()
            except Exception:
                logger.exception("Could not generate the dashboard for an HTTP request")
                body = b"Dashboard unavailable"
                await send(
                    {
                        "type": "http.response.start",
                        "status": 503,
                        "headers": [
                            (b"content-type", b"text/plain; charset=utf-8"),
                            (b"content-length", str(len(body)).encode("ascii")),
                        ],
                    }
                )
                await send({"type": "http.response.body", "body": body})
                return

        body = dashboard_path.read_bytes()
        await send(
            {
                "type": "http.response.start",
                "status": 200,
                "headers": [
                    (b"content-type", b"text/html; charset=utf-8"),
                    (b"cache-control", b"no-store"),
                    (b"content-length", str(len(body)).encode("ascii")),
                ],
            }
        )
        await send({"type": "http.response.body", "body": b"" if scope["method"] == "HEAD" else body})

    async def _serve_workbook(self, scope: dict, receive: Any, send: Any) -> None:
        """Generate and serve the current workbook through Basic Auth."""
        from starlette.background import BackgroundTask
        from starlette.responses import FileResponse

        method = scope.get("method")
        if method not in {"GET", "HEAD"}:
            body = b"Method Not Allowed"
            await send(
                {
                    "type": "http.response.start",
                    "status": 405,
                    "headers": [
                        (b"content-type", b"text/plain; charset=utf-8"),
                        (b"allow", b"GET, HEAD"),
                        (b"content-length", str(len(body)).encode("ascii")),
                    ],
                }
            )
            await send({"type": "http.response.body", "body": body})
            return

        expected_username, expected_password = _download_credentials()
        if not expected_username or not expected_password:
            body = b"Workbook download is not configured"
            await send(
                {
                    "type": "http.response.start",
                    "status": 503,
                    "headers": [
                        (b"content-type", b"text/plain; charset=utf-8"),
                        (b"content-length", str(len(body)).encode("ascii")),
                    ],
                }
            )
            await send({"type": "http.response.body", "body": body})
            return

        if not _basic_auth_is_valid(scope):
            body = b"Authentication required"
            await send(
                {
                    "type": "http.response.start",
                    "status": 401,
                    "headers": [
                        (b"content-type", b"text/plain; charset=utf-8"),
                        (b"www-authenticate", b'Basic realm="Event Hunter workbook"'),
                        (b"content-length", str(len(body)).encode("ascii")),
                    ],
                }
            )
            await send({"type": "http.response.body", "body": body})
            return

        temp_file = tempfile.NamedTemporaryFile(
            prefix="event-hunter-",
            suffix=".xlsx",
            delete=False,
        )
        workbook_path = Path(temp_file.name)
        temp_file.close()
        try:
            _configure_database_module()
            import export_xlsx

            export_xlsx.export(str(workbook_path))
        except Exception:
            workbook_path.unlink(missing_ok=True)
            logger.exception("Could not generate the workbook for an HTTP request")
            body = b"Workbook unavailable"
            await send(
                {
                    "type": "http.response.start",
                    "status": 503,
                    "headers": [
                        (b"content-type", b"text/plain; charset=utf-8"),
                        (b"content-length", str(len(body)).encode("ascii")),
                    ],
                }
            )
            await send({"type": "http.response.body", "body": body})
            return

        response = FileResponse(
            workbook_path,
            media_type=WORKBOOK_MEDIA_TYPE,
            filename="Event_Hunter.xlsx",
            headers={"cache-control": "no-store"},
            background=BackgroundTask(workbook_path.unlink, missing_ok=True),
        )
        await response(scope, receive, send)

    async def _require_basic_auth(self, scope: dict, send: Any, realm: str) -> bool:
        expected_username, expected_password = _download_credentials()
        if not expected_username or not expected_password:
            await _send_asgi_response(
                send,
                503,
                b"Dashboard actions are not configured",
                content_type="text/plain; charset=utf-8",
            )
            return False
        if _basic_auth_is_valid(scope):
            return True
        await _send_asgi_response(
            send,
            401,
            b"Authentication required",
            content_type="text/plain; charset=utf-8",
            extra_headers=[(b"www-authenticate", f'Basic realm="{realm}"'.encode("ascii"))],
        )
        return False

    async def _start_scan(self, scope: dict, send: Any) -> None:
        if scope.get("method") != "POST":
            await _send_asgi_response(
                send,
                405,
                b"Method Not Allowed",
                content_type="text/plain; charset=utf-8",
                extra_headers=[(b"allow", b"POST")],
            )
            return
        if not await self._require_basic_auth(scope, send, "Event Hunter"):
            return
        try:
            payload = json.loads(start_scan())
        except Exception:
            logger.exception("Could not start a dashboard scan")
            await _send_json_response(send, 500, {"error": "Could not start scan"})
            return
        await _send_json_response(send, 200, payload)

    async def _serve_scan_status(self, scope: dict, send: Any, job_id: str) -> None:
        if scope.get("method") != "GET":
            await _send_asgi_response(
                send,
                405,
                b"Method Not Allowed",
                content_type="text/plain; charset=utf-8",
                extra_headers=[(b"allow", b"GET")],
            )
            return
        if not await self._require_basic_auth(scope, send, "Event Hunter"):
            return
        if not job_id:
            await _send_json_response(send, 404, {"status": "not_found"})
            return
        try:
            payload = json.loads(get_scan_status(job_id))
        except Exception:
            logger.exception("Could not read dashboard scan status for %s", job_id)
            await _send_json_response(send, 500, {"error": "Could not read scan status"})
            return
        await _send_json_response(send, 200, payload)


def create_server():
    """Build the FastMCP server and register the public tools."""
    try:
        from mcp.server.fastmcp import FastMCP
    except ImportError as exc:  # pragma: no cover - exercised by the CLI only
        raise RuntimeError(
            "The MCP SDK is not installed. Run: python3 -m pip install -r requirements.txt"
        ) from exc

    _configure_database_module()
    import db

    db.init_db()
    db.recover_running_scan_jobs()
    return _register_tools(
        FastMCP(
            "us-marketing-event-hunter",
            host="0.0.0.0",
            port=PORT,
            streamable_http_path="/mcp",
            stateless_http=True,
            json_response=True,
        )
    )


def _register_tools(server: Any) -> Any:
    @server.tool()
    def get_database_status() -> str:
        """Return SQLite row counts and the database path."""
        return database_status()

    @server.tool()
    def get_events(limit: int = 100, active_only: bool = True, profile_id: str | None = None) -> str:
        """List event records from the local database."""
        return list_events(limit, active_only, profile_id)

    @server.tool()
    def get_event_candidates(limit: int = 100) -> str:
        """List event stubs that still need a public source or adapter."""
        return list_candidates(limit)

    @server.tool()
    def get_speakers(limit: int = 100, active_only: bool = True) -> str:
        """List active or historical public speaker records."""
        return list_speakers(limit, active_only)

    @server.tool()
    def get_exhibitors(limit: int = 100, active_only: bool = True) -> str:
        """List active or historical public exhibitor records."""
        return list_exhibitors(limit, active_only)

    @server.tool(name="create_targeting_profile")
    def create_targeting_profile_tool(
        name: str,
        industries: Any,
        target_states: Any = None,
        event_types: Any = None,
        target_audiences: Any = None,
        date_range: Any = "next_12_months",
        exclusions: Any = None,
        profile_id: str | None = None,
    ) -> str:
        """Create or update a profile for targeted U.S. event discovery."""
        return create_targeting_profile(
            name, industries, target_states, event_types, target_audiences,
            date_range, exclusions, profile_id,
        )

    @server.tool(name="update_targeting_profile")
    def update_targeting_profile_tool(
        profile_id: str,
        name: str | None = None,
        industries: Any = None,
        target_states: Any = None,
        event_types: Any = None,
        target_audiences: Any = None,
        date_range: Any = None,
        exclusions: Any = None,
    ) -> str:
        """Update fields on an existing targeting profile."""
        return update_targeting_profile(
            profile_id, name, industries, target_states, event_types,
            target_audiences, date_range, exclusions,
        )

    @server.tool(name="list_targeting_profiles")
    def list_targeting_profiles_tool() -> str:
        """List saved targeting profiles."""
        return list_targeting_profiles()

    @server.tool(name="get_targeting_profile")
    def get_targeting_profile_tool(profile_id: str) -> str:
        """Return a saved targeting profile and its matched events."""
        return get_targeting_profile(profile_id)

    @server.tool(name="delete_targeting_profile")
    def delete_targeting_profile_tool(profile_id: str) -> str:
        """Delete a saved targeting profile."""
        return delete_targeting_profile(profile_id)

    @server.tool(name="get_targeting_profile_events")
    def get_targeting_profile_events_tool(profile_id: str, limit: int = 100) -> str:
        """List events matched to a saved targeting profile."""
        return list_profile_events(profile_id, limit)

    @server.tool()
    def get_recent_changes(limit: int = 100) -> str:
        """List recent additions, removals, metadata changes, and errors."""
        return recent_changes(limit)

    @server.tool(name="start_scan")
    def start_scan_tool(with_aggregators: bool = False, profile_id: str | None = None) -> str:
        """Start a background scan, optionally scoped to a targeting profile."""
        return start_scan(with_aggregators, profile_id)

    @server.tool(name="get_scan_status")
    def get_scan_status_tool(job_id: str) -> str:
        """Return the full status row for a background scan job."""
        return get_scan_status(job_id)

    @server.tool(name="get_dashboard_url")
    def get_dashboard_url_tool() -> str:
        """Return the hosted dashboard URL configured for this deployment."""
        return get_dashboard_url()

    @server.tool()
    def export_event_workbook(output_path: str | None = None) -> str:
        """Export the current database view to an XLSX workbook."""
        return export_workbook(output_path)

    return server


def create_http_app() -> Any:
    """Create the authenticated Streamable HTTP ASGI app for Render."""
    server = create_server()
    try:
        # Refresh the persisted HTML after deploys so template changes (such as
        # the workbook download link) appear before the next scheduled scan.
        _dashboard_path()
    except Exception:
        logger.exception("Could not refresh the dashboard during HTTP startup")
    http_factory = getattr(server, "streamable_http_app", None)
    if not callable(http_factory):
        raise RuntimeError(
            "Installed MCP SDK does not expose FastMCP.streamable_http_app(); "
            "upgrade the MCP SDK before starting HTTP transport."
        )
    # Keep MCP protected while making the read-only dashboard directly
    # viewable from the configured Render URL. OAuth discovery and login
    # endpoints sit outside the bearer-token gate.
    return DashboardMiddleware(
        OAuthMiddleware(BearerTokenMiddleware(http_factory())),
        DEFAULT_DASHBOARD_PATH,
    )


app = create_http_app() if MCP_TRANSPORT != "stdio" else None


def run_http() -> None:
    try:
        import uvicorn
    except ImportError as exc:  # pragma: no cover - deployment configuration error
        raise RuntimeError("HTTP transport requires uvicorn in requirements.txt") from exc
    uvicorn.run(create_http_app(), host="0.0.0.0", port=PORT, lifespan="on")


if __name__ == "__main__":
    if MCP_TRANSPORT == "stdio":
        create_server().run(transport="stdio")
    else:
        run_http()
