#!/usr/bin/env python3
"""Serve the dashboard and expose the event-hunter scraper over localhost."""

from __future__ import annotations

import json
import os
import re
import sys
import hmac
from datetime import datetime, timedelta, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse


PROJECT_ROOT = Path(__file__).resolve().parent
FRONTEND_ROOT = Path(
    os.getenv("EVENT_HUNTER_FRONTEND_ROOT", str(PROJECT_ROOT / "frontend"))
).expanduser().resolve()
# The scraper ships with this project.  EVENT_HUNTER_SCRAPER_ROOT remains an
# escape hatch for local development when the scraper is kept in a sibling
# checkout.
SCRAPER_ROOT = Path(
    os.getenv("EVENT_HUNTER_SCRAPER_ROOT", str(PROJECT_ROOT / "scraper"))
).expanduser().resolve()
SCHEDULE_TOKEN = os.getenv("EVENT_HUNTER_SCHEDULE_TOKEN", "").strip()
EXPORT_PATH = Path(
    os.getenv("EVENT_HUNTER_EXPORT_PATH", str(SCRAPER_ROOT / "Event Hunter.xlsx"))
).expanduser().resolve()
sys.path.insert(0, str(SCRAPER_ROOT))

import db  # noqa: E402
import mcp_server  # noqa: E402

# Create the schema on a fresh deployment before the first health check. The
# bundled SQLite snapshot still provides the current local event data when it
# is present, while a clean checkout starts as an empty but healthy database.
db.init_db()


MONTHS = {name: index for index, name in enumerate(("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"))}
RANGE_DAYS = {"30d": 30, "90d": 90, "6m": 183, "12m": 365}
LOGO_COLORS = ["#737373", "#8a8a8a", "#626262", "#969696"]


def parse_start_date(value: str | None) -> datetime | None:
    if not value:
        return None
    match = re.search(r"(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+(\d{1,2})(?:[^0-9]*\d{1,2})?[^0-9]+(20\d{2})", value)
    if not match:
        return None
    return datetime(int(match.group(3)), MONTHS[match.group(1)] + 1, int(match.group(2)), tzinfo=timezone.utc)


def display_verified(value: str | None) -> str:
    if not value:
        return "Not checked"
    try:
        timestamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return timestamp.strftime("%b %d, %Y").replace(" 0", " ")
    except ValueError:
        return value


def in_range(event: dict, range_key: str) -> bool:
    if range_key in ("since_last_sync", "all"):
        return True
    start = parse_start_date(event.get("dates"))
    days = RANGE_DAYS.get(range_key)
    if not start or not days:
        return False
    today = datetime.now(timezone.utc)
    return today <= start <= today + timedelta(days=days)


def is_current_or_future(event: dict) -> bool:
    start = parse_start_date(event.get("dates"))
    if not start:
        return True  # Keep TBD dates, matching the Excel export behavior.
    return start.date() >= datetime.now(timezone.utc).date()


def read_events(range_key: str = "since_last_sync") -> list[dict]:
    with db.get_conn() as conn:
        event_rows = conn.execute(
            "SELECT * FROM events WHERE 1 = 1 ORDER BY rowid DESC"
        ).fetchall()
        speaker_rows = conn.execute(
            "SELECT * FROM speakers WHERE is_active = 1 ORDER BY rowid"
        ).fetchall()

    speakers_by_event: dict[str, list[dict]] = {}
    for row in speaker_rows:
        speakers_by_event.setdefault(row["event_id"], []).append(dict(row))

    results = []
    for index, row in enumerate(event_rows):
        event = dict(row)
        if not is_current_or_future(event):
            continue
        if not in_range(event, range_key):
            continue
        event_speakers = speakers_by_event.get(event["event_id"], [])
        start = parse_start_date(event.get("dates"))
        speaker_cards = [
            {
                "name": speaker.get("name"),
                "role": ", ".join(part for part in (speaker.get("title"), speaker.get("company")) if part),
                "initials": "".join(part[0] for part in speaker.get("name", "?").split()[:2]).upper(),
                "color": LOGO_COLORS[index % len(LOGO_COLORS)],
                "profile_url": speaker.get("profile_url"),
            }
            for speaker in event_speakers
        ]
        results.append(
            {
                "id": index + 1,
                "eventId": event["event_id"],
                "name": event["name"],
                "type": event.get("directory_type") or "Conference",
                "date": event.get("dates") or "Date TBD",
                "month": start.strftime("%b") if start else "",
                "location": event.get("location") or "Location TBD",
                "region": event.get("region") or "US",
                "speakers": speaker_cards,
                "speakerCount": len(speaker_cards),
                "verified": display_verified(event.get("last_checked_at")),
                "description": event.get("notes") or event.get("focus_area") or "Tracked event from the local scraper.",
                "audience": event.get("focus_area") or "Marketing professionals",
                "size": event.get("est_attendees") or "Not specified",
                "sponsorship": "Not specified",
                "website": event.get("event_url") or "#",
                "logo": (event.get("name") or "?")[0].upper(),
                "logoColor": LOGO_COLORS[index % len(LOGO_COLORS)],
                "shortlisted": False,
            }
        )
    return results


def send_json(handler: SimpleHTTPRequestHandler, payload: dict, status: int = 200) -> None:
    body = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.send_header("Access-Control-Allow-Origin", "*")
    handler.end_headers()
    handler.wfile.write(body)


class DashboardHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(FRONTEND_ROOT), **kwargs)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/health":
            send_json(self, {"ok": True, "database": json.loads(mcp_server.database_status())})
            return
        if parsed.path == "/api/events":
            range_key = parse_qs(parsed.query).get("range", ["since_last_sync"])[0]
            send_json(self, {"events": read_events(range_key), "range": range_key})
            return
        super().do_GET()

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path not in ("/api/scrape", "/api/discover", "/api/scheduled-scrape"):
            send_json(self, {"error": "Not found"}, 404)
            return

        if parsed.path == "/api/scheduled-scrape" and (
            not SCHEDULE_TOKEN
            or not hmac.compare_digest(
                self.headers.get("X-Event-Hunter-Token", ""), SCHEDULE_TOKEN
            )
        ):
            send_json(self, {"error": "Unauthorized"}, 401)
            return

        length = int(self.headers.get("Content-Length", "0"))
        raw_body = self.rfile.read(length) if length else b"{}"
        body = json.loads(raw_body.decode("utf-8") or "{}")

        try:
            if parsed.path == "/api/discover":
                result = json.loads(mcp_server.discover_new_events())
            else:
                import export_xlsx
                import run

                summary = run.run_once(with_aggregators=bool(body.get("includeDiscovery", True)))
                export_xlsx.export(str(EXPORT_PATH))
                result = {"summary": summary}
            send_json(self, {"ok": True, **result})
        except Exception as exc:  # surface scraper failures to the dashboard
            send_json(self, {"ok": False, "error": str(exc)}, 500)


if __name__ == "__main__":
    port_arg = sys.argv[1] if len(sys.argv) > 1 else None
    port = int(port_arg or os.getenv("PORT", "4174"))
    host = os.getenv("HOST", "0.0.0.0")
    server = ThreadingHTTPServer((host, port), DashboardHandler)
    display_host = "127.0.0.1" if host in ("0.0.0.0", "::") else host
    print(f"EventScout dashboard + API running at http://{display_host}:{port}")
    print("GET /api/events?range=30d | POST /api/scrape | POST /api/discover")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
