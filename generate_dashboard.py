#!/usr/bin/env python3
"""Generate the self-contained, read-only Event Hunter UI from SQLite."""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

import db
from date_utils import parse_event_date
from event_validation import is_us_location


BASE_DIR = Path(__file__).resolve().parent
DB_PATH = Path(os.getenv("DB_PATH", str(BASE_DIR / "db" / "conferences.db"))).expanduser()
OUTPUT_DIR = Path(os.getenv("DASHBOARD_OUTPUT_DIR", str(BASE_DIR))).expanduser()
DEFAULT_OUTPUT_PATH = Path(
    os.getenv("DASHBOARD_OUTPUT_PATH", str(OUTPUT_DIR / "dashboard.html"))
).expanduser()
UI_COLORS = ("#6c5ce7", "#e28c71", "#5bb88c", "#5291c4", "#da9e52", "#d77d9a")


def _script_json(value: object) -> str:
    """Serialize data safely for an inline script tag."""
    return json.dumps(value, ensure_ascii=False, default=str).replace("</", "<\\/")


def _read_data() -> tuple[
    list[dict], dict[str, int], dict[str, int], dict[str, list[dict]], str | None, int, int,
    dict[str, list[str]], list[dict]
]:
    db.DB_PATH = DB_PATH
    db.init_db()
    with db.get_conn() as conn:
        event_rows = [dict(row) for row in conn.execute("SELECT * FROM events")]
        speaker_rows = [
            dict(row)
            for row in conn.execute("SELECT * FROM speakers WHERE is_active = 1")
        ]
        exhibitor_rows = [
            dict(row)
            for row in conn.execute("SELECT * FROM exhibitors WHERE is_active = 1")
        ]
        profile_rows = [
            dict(row)
            for row in conn.execute(
                "SELECT profile_id, name FROM targeting_profiles ORDER BY name COLLATE NOCASE"
            )
        ]
        profile_names_by_event: dict[str, list[str]] = {}
        for row in conn.execute(
            """SELECT m.event_id, p.name
               FROM event_profile_matches m
               JOIN targeting_profiles p ON p.profile_id = m.profile_id
               ORDER BY p.name COLLATE NOCASE"""
        ):
            profile_names_by_event.setdefault(row["event_id"], []).append(row["name"])
        latest_scan = conn.execute(
            """SELECT finished_at, events_found FROM jobs
               WHERE status = 'complete' AND finished_at IS NOT NULL
               ORDER BY finished_at DESC LIMIT 1"""
        ).fetchone()

    speaker_counts: dict[str, int] = {}
    speaker_records: dict[str, list[dict]] = {}
    for speaker in speaker_rows:
        event_id = speaker["event_id"]
        speaker_counts[event_id] = speaker_counts.get(event_id, 0) + 1
        speaker_records.setdefault(event_id, []).append(speaker)

    exhibitor_counts: dict[str, int] = {}
    for exhibitor in exhibitor_rows:
        event_id = exhibitor["event_id"]
        exhibitor_counts[event_id] = exhibitor_counts.get(event_id, 0) + 1

    today = datetime.now(timezone.utc).date()
    events: list[dict] = []
    for event in event_rows:
        parsed_date = parse_event_date(event.get("dates"))
        if parsed_date is None or parsed_date.date() < today:
            continue
        if str(event.get("region") or "US").upper() != "US":
            continue
        if not is_us_location(event.get("location")):
            continue
        event["_parsed_date"] = parsed_date
        events.append(event)

    events.sort(key=lambda item: (item["_parsed_date"], str(item.get("name") or "").casefold()))
    latest_scan_at = latest_scan["finished_at"] if latest_scan else None
    latest_scan_event_count = int(latest_scan["events_found"] or 0) if latest_scan else len(events)
    if not latest_scan_at:
        checked_times = [str(event.get("last_checked_at")) for event in event_rows if event.get("last_checked_at")]
        latest_scan_at = max(checked_times) if checked_times else None
    if not latest_scan:
        latest_scan_event_count = len(events)
    return (
        events,
        speaker_counts,
        exhibitor_counts,
        speaker_records,
        latest_scan_at,
        latest_scan_event_count,
        len(event_rows),
        profile_names_by_event,
        profile_rows,
    )


def _display_date(value: object) -> str:
    parsed = parse_event_date(str(value or ""))
    if parsed is None:
        return ""
    return parsed.strftime("%b %d, %Y").replace(" 0", " ")


def _display_verified(value: object) -> str:
    """Format verification timestamps for people, never expose raw ISO values."""
    if not value:
        return "Not yet verified"
    if isinstance(value, datetime):
        parsed = value
    else:
        try:
            parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except ValueError:
            return "Recently"
    return parsed.strftime("%b %d").replace(" 0", " ")


def _display_city(value: object) -> str:
    location = " ".join(str(value or "").split()).strip()
    return location.split(",", 1)[0].strip() if location else "Location not listed"


def _initials(name: str) -> str:
    parts = [part for part in str(name).split() if part]
    return "".join(part[0] for part in parts[:2]).upper() or "?"


def _legacy_events(
    events: list[dict],
    speaker_counts: dict[str, int],
    speaker_records: dict[str, list[dict]],
    profile_names_by_event: dict[str, list[str]] | None = None,
) -> list[dict]:
    """Map verified SQLite rows to the retained Event Hunter UI data shape."""
    result: list[dict] = []
    for index, event in enumerate(events, start=1):
        event_id = event["event_id"]
        speakers = []
        for speaker_index, speaker in enumerate(speaker_records.get(event_id, [])[:8]):
            role_parts = [speaker.get("title"), speaker.get("company")]
            role = ", ".join(str(part).strip() for part in role_parts if part) or "Public speaker"
            speakers.append({
                "name": speaker["name"],
                "role": role,
                "initials": _initials(speaker["name"]),
                "color": UI_COLORS[speaker_index % len(UI_COLORS)],
            })
        name = str(event.get("name") or "Event")
        speaker_count = speaker_counts.get(event_id, 0)
        lineup_status = str(event.get("lineup_status") or "").strip().casefold()
        speaker_source_url = str(event.get("speaker_source_url") or "").strip()
        if speaker_count:
            speaker_summary = f"{speaker_count} speakers"
        elif speaker_source_url and lineup_status in {"confirmed lineup", "partial lineup"}:
            speaker_summary = "0 speakers"
        else:
            speaker_summary = "Speaker list not yet published"
        result.append({
            "id": index,
            "name": name,
            "type": "Conference",
            "date": _display_date(event.get("dates")),
            "month": _display_date(event.get("dates"))[:3],
            "location": event.get("location") or "",
            "city": _display_city(event.get("location")),
            "region": event.get("region") or "US",
            "industry": event.get("industry") or "general",
            "profileNames": (profile_names_by_event or {}).get(event_id, []),
            "profile_names": (profile_names_by_event or {}).get(event_id, []),
            "speakers": speakers,
            "speakerCount": speaker_count,
            "speakerSummary": speaker_summary,
            "verified": _display_verified(event.get("last_checked_at")),
            "description": event.get("notes") or event.get("focus_area") or "Public event listing.",
            "audience": event.get("focus_area") or "Marketing and commerce professionals",
            "size": event.get("est_attendees") or "Not specified",
            "sponsorship": "Not listed",
            "website": event.get("event_url") or "#",
            "logo": name[:1].upper(),
            "logoColor": UI_COLORS[(index - 1) % len(UI_COLORS)],
            "shortlisted": False,
        })
    return result


def _dashboard_html(
    events: list[dict],
    speaker_counts: dict[str, int],
    exhibitor_counts: dict[str, int],
    speaker_records: dict[str, list[dict]],
    latest_scan_at: str | None,
    latest_scan_event_count: int,
    total_event_rows: int,
    profile_names_by_event: dict[str, list[str]] | None = None,
    targeting_profiles: list[dict] | None = None,
) -> str:
    template_path = BASE_DIR / "index.html"
    stylesheet_path = BASE_DIR / "styles.css"
    script_path = BASE_DIR / "app.js"
    template = template_path.read_text(encoding="utf-8")
    stylesheet = stylesheet_path.read_text(encoding="utf-8")
    script = script_path.read_text(encoding="utf-8")

    # Keep the legacy template unchanged while adding the generated
    # dashboard's profile/industry selector at render time.
    sort_marker = '<label class="sort-inline">Order <select id="sort-filter"'
    if 'id="profile-filter"' not in template and sort_marker in template:
        template = template.replace(
            sort_marker,
            '<label class="sort-inline">Filter <select id="profile-filter" '
            'aria-label="Filter events by profile or industry"><option value="all">'
            f'All events</option></select></label>{sort_marker}',
        )

    # The standalone file keeps the prior visual UI but carries its data and
    # behavior inline. Remove Google Fonts and file references so opening the
    # file never requires a service, package, or external asset.
    template = re.sub(r"\s*<link rel=\"preconnect\"[^>]+>\s*", "\n", template)
    template = re.sub(r"\s*<link href=\"https://fonts\.googleapis\.com[^>]+>\s*", "\n", template)
    stylesheet = re.sub(r"@import\s+url\([^)]*\);\s*", "", stylesheet)
    template = template.replace(
        '<link rel="stylesheet" href="./styles.css" />',
        f"<style>\n{stylesheet}\n</style>",
    )

    display_events = _legacy_events(events, speaker_counts, speaker_records, profile_names_by_event)
    event_ids = {event["event_id"] for event in events}
    summary = {
        "events_calendar_rows": len(display_events),
        "total_event_rows": total_event_rows,
        "active_speakers": sum(count for event_id, count in speaker_counts.items() if event_id in event_ids),
        "active_exhibitors": sum(exhibitor_counts.values()),
        "last_scan_display": _display_verified(latest_scan_at) if latest_scan_at else "Not recorded",
        "last_scan_event_count": latest_scan_event_count,
        "automatic_scan_schedule": "Weekly on Mondays at 08:00 UTC",
        "targeting_profiles": targeting_profiles or [],
    }
    inline_script = (
        f"<script>window.__EVENT_HUNTER_EVENTS__ = {_script_json(display_events)};</script>"
        f"<script>window.__EVENT_HUNTER_SUMMARY__ = {_script_json(summary)};</script>"
        f"<script>\n{script}\n</script>"
    )
    template = template.replace('<script src="./app.js"></script>', inline_script)
    if "./styles.css" in template or "./app.js" in template:
        raise RuntimeError("Dashboard template still contains an external local asset reference")
    return template


def generate_dashboard(output_path: str | Path | None = None) -> Path:
    """Generate the dashboard and return its absolute path."""
    requested = Path(output_path).expanduser() if output_path else DEFAULT_OUTPUT_PATH
    requested = requested.resolve()
    requested.parent.mkdir(parents=True, exist_ok=True)
    (
        events,
        speaker_counts,
        exhibitor_counts,
        speaker_records,
        latest_scan_at,
        latest_scan_event_count,
        total_event_rows,
        profile_names_by_event,
        targeting_profiles,
    ) = _read_data()
    requested.write_text(
        _dashboard_html(
            events,
            speaker_counts,
            exhibitor_counts,
            speaker_records,
            latest_scan_at,
            latest_scan_event_count,
            total_event_rows,
            profile_names_by_event,
            targeting_profiles,
        ),
        encoding="utf-8",
    )
    return requested


if __name__ == "__main__":
    import sys

    output = sys.argv[1] if len(sys.argv) > 1 else None
    print(generate_dashboard(output))
