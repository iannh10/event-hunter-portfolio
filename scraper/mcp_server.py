#!/usr/bin/env python3
"""Local stdio and remote Streamable HTTP MCP bridge for Event Hunter."""

from __future__ import annotations

import hmac
import json
import logging
import os
import sqlite3
import sys
import threading
import uuid
from pathlib import Path
from typing import Any, Iterable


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
PORT = int(os.getenv("PORT", "8000"))
MCP_TRANSPORT = os.getenv("MCP_TRANSPORT", "stdio").casefold()
_TABLES = {"events", "speakers", "exhibitors", "change_log", "jobs"}
logger = logging.getLogger("event_hunter.mcp")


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


def list_events(limit: int = 100, active_only: bool = True) -> str:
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


def recent_changes(limit: int = 100) -> str:
    return _json({"changes": _read_table("change_log", limit, active_only=False)})


def database_status() -> str:
    """Return row counts and database location for a quick health check."""
    _configure_database_module()
    import db

    db.init_db()
    with _connect() as conn:
        result: dict[str, Any] = {"database": str(DB_PATH)}
        for table in ("events", "speakers", "exhibitors", "change_log", "page_cache", "jobs"):
            exists = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                (table,),
            ).fetchone()
            if exists:
                result[table] = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    return _json(result)


def _event_count() -> int:
    with _connect() as conn:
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

        summary: dict[str, Any] = {"refresh": run.run_once()}
        if with_aggregators:
            summary["discovery"] = run.run_aggregators()
        artifacts = _refresh_artifacts()
        db.finish_scan_job(job_id, "complete", _event_count())
        logger.info("Scan %s completed: %s", job_id, _json({"summary": summary, **artifacts}))
    except Exception as exc:  # pragma: no cover - exercised by worker failure tests
        error = str(exc) or type(exc).__name__
        logger.exception("Scan %s failed", job_id)
        try:
            db.finish_scan_job(job_id, "failed", _event_count() if DB_PATH.exists() else 0, error)
        except Exception:
            logger.exception("Could not persist failure for scan %s", job_id)


def start_scan(with_aggregators: bool = False) -> str:
    """Start a background scrape and return its persistent job record."""
    _configure_database_module()
    import db

    db.init_db()
    requested_job_id = uuid.uuid4().hex
    job, created = db.claim_scan_job(requested_job_id)
    if not created:
        return _json({"job_id": job["job_id"], "status": job["status"]})

    worker = threading.Thread(
        target=_scan_worker,
        args=(requested_job_id, bool(with_aggregators)),
        name=f"event-hunter-scan-{requested_job_id[:8]}",
        daemon=True,
    )
    worker.start()
    return _json({"job_id": requested_job_id, "status": "running"})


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
        expected = f"Bearer {self.expected_token}"
        valid = bool(self.expected_token) and hmac.compare_digest(authorization, expected)
        if not valid:
            body = b'{"error":"unauthorized"}'
            await send(
                {
                    "type": "http.response.start",
                    "status": 401,
                    "headers": [
                        (b"content-type", b"application/json"),
                        (b"www-authenticate", b"Bearer"),
                        (b"content-length", str(len(body)).encode("ascii")),
                    ],
                }
            )
            await send({"type": "http.response.body", "body": body})
            return
        await self.app(scope, receive, send)


class DashboardMiddleware:
    """Serve the generated dashboard without exposing the MCP endpoint."""

    def __init__(self, app: Any, dashboard_path: Path) -> None:
        self.app = app
        self.dashboard_path = dashboard_path

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        if scope["type"] != "http" or scope.get("path") != "/dashboard.html":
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
    def get_events(limit: int = 100, active_only: bool = True) -> str:
        """List event records from the local database."""
        return list_events(limit, active_only)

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

    @server.tool()
    def get_recent_changes(limit: int = 100) -> str:
        """List recent additions, removals, metadata changes, and errors."""
        return recent_changes(limit)

    @server.tool(name="start_scan")
    def start_scan_tool(with_aggregators: bool = False) -> str:
        """Start a background scan and return its job ID immediately."""
        return start_scan(with_aggregators)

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
    http_factory = getattr(server, "streamable_http_app", None)
    if not callable(http_factory):
        raise RuntimeError(
            "Installed MCP SDK does not expose FastMCP.streamable_http_app(); "
            "upgrade the MCP SDK before starting HTTP transport."
        )
    # Keep MCP protected while making the read-only dashboard directly
    # viewable from the configured Render URL.
    return DashboardMiddleware(
        BearerTokenMiddleware(http_factory()),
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
