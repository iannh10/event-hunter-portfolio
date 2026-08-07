#!/usr/bin/env python3
"""MCP bridge for the U.S. Marketing Event Hunter.

This module gives Claude Code (or another MCP client) a small interface for
reviewing the database, refreshing tracked events, running on-demand directory
discovery, opening the static dashboard, and exporting the workbook.

The MCP dependency is imported only when the server is started. That keeps the
database-facing functions importable and testable before the optional SDK is
installed.
"""

from __future__ import annotations

import json
import os
import sqlite3
import sys
from pathlib import Path
from typing import Any, Iterable


# The MCP entrypoint lives under scraper/, but the project data and canonical
# compatibility modules live at the repository root. Put the root first so
# every tool uses the same database and export code when Claude launches this
# file directly.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

DB_PATH = Path(
    os.getenv("EVENT_HUNTER_DB_PATH", str(PROJECT_ROOT / "db" / "conferences.db"))
).expanduser()
DEFAULT_EXPORT_PATH = Path(
    os.getenv("EVENT_HUNTER_EXPORT_PATH", str(PROJECT_ROOT / "Event Hunter.xlsx"))
).expanduser()
_TABLES = {"events", "speakers", "exhibitors", "change_log"}


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, default=str)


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
        event for event in events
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
    with _connect() as conn:
        result: dict[str, Any] = {"database": str(DB_PATH)}
        for table in ("events", "speakers", "exhibitors", "change_log", "page_cache"):
            exists = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                (table,),
            ).fetchone()
            if exists:
                result[table] = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    return _json(result)


def discover_new_events() -> str:
    """Fetch configured directory pages and report new event candidates."""
    import db

    db.init_db()
    before = {
        event.get("event_id")
        for event in json.loads(list_events(5000, active_only=False))["events"]
    }
    import run

    discovery_summary = run.run_aggregators()
    after = json.loads(list_events(5000, active_only=False))["events"]
    added = [event for event in after if event.get("event_id") not in before]
    artifacts = _refresh_artifacts()
    return _json({
        "added": added,
        "count": len(added),
        "summary": discovery_summary,
        **artifacts,
    })


def refresh_scraper() -> str:
    """Refresh tracked speaker/exhibitor pages without web discovery."""
    import run

    summary = run.run_once()
    return _json({"summary": summary, **_refresh_artifacts()})


def _dashboard_path() -> Path:
    import generate_dashboard

    generate_dashboard.DB_PATH = DB_PATH
    return generate_dashboard.generate_dashboard()


def _workbook_path(output_path: str | None = None) -> Path:
    requested = Path(output_path) if output_path else DEFAULT_EXPORT_PATH
    if not requested.is_absolute():
        requested = PROJECT_ROOT / requested
    requested = requested.resolve()
    if output_path:
        try:
            requested.relative_to(PROJECT_ROOT)
        except ValueError as exc:
            raise ValueError("output_path must stay inside the event-hunter project") from exc
    return requested


def _refresh_artifacts(output_path: str | None = None) -> dict[str, str]:
    """Write the workbook and matching dashboard from the same SQLite state."""
    import export_xlsx

    workbook_path = _workbook_path(output_path)
    export_xlsx.export(str(workbook_path))
    dashboard_path = _dashboard_path()
    return {
        "workbook_path": str(workbook_path),
        "dashboard_path": str(dashboard_path),
    }


def _open_dashboard() -> str:
    """Regenerate the local read-only dashboard and open it in a browser."""
    import webbrowser

    artifacts = _refresh_artifacts()
    dashboard_path = Path(artifacts["dashboard_path"])
    opened = webbrowser.open(dashboard_path.as_uri())
    return _json({**artifacts, "opened": bool(opened)})


def export_workbook(output_path: str | None = None) -> str:
    """Export the workbook inside the project directory."""
    artifacts = _refresh_artifacts(output_path)
    return _json(artifacts)


def create_server():
    """Build the FastMCP server and register the public tools."""
    try:
        from mcp.server.fastmcp import FastMCP
    except ImportError as exc:  # pragma: no cover - exercised by the CLI only
        raise RuntimeError(
            "The MCP SDK is not installed. Run: python3 -m pip install -r requirements.txt"
        ) from exc

    server = FastMCP("us-marketing-event-hunter")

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

    @server.tool()
    def discover_conferences() -> str:
        """Fetch configured marketing/retail/CPG directories on demand.

        This tool never runs from the scheduled refresh. It fetches only the
        known source URLs in config/discovery.yml, rejects academic and
        incomplete/non-U.S. candidates, and stores verified upcoming events.
        """
        return discover_new_events()

    @server.tool()
    def refresh_event_data() -> str:
        """Refresh tracked speaker and exhibitor pages without discovery."""
        return refresh_scraper()

    @server.tool()
    def open_dashboard() -> str:
        """Regenerate and open the self-contained read-only dashboard."""
        return _open_dashboard()

    @server.tool()
    def export_event_workbook(output_path: str | None = None) -> str:
        """Export the current database view to an XLSX workbook."""
        return export_workbook(output_path)

    return server


if __name__ == "__main__":
    create_server().run()
