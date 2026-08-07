#!/usr/bin/env python3
"""Find and safely remove invalid event rows from the SQLite source of truth.

The command is dry-run by default. Applying changes requires both ``--apply``
and an explicit, non-existing ``--backup`` path so the database is copied
before any rows are removed.
"""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

import db
from adapters.confs_tech_aggregator import EXCLUDE_PATTERNS, academic_exclusion_reason
from date_utils import parse_event_date
from event_validation import is_us_location


PLACEHOLDER_REASONS = {
    "dates": "placeholder date",
    "location": "placeholder location",
    "focus_area": "placeholder focus area",
    "event_url": "placeholder event URL",
}
PLACEHOLDER_VALUES = ("tbd", "various", "unknown")


def _is_placeholder(value: object) -> bool:
    normalized = " ".join(str(value or "").casefold().split())
    return normalized in PLACEHOLDER_VALUES or any(
        normalized.startswith(f"{token} ") for token in PLACEHOLDER_VALUES
    )


def find_invalid_events(conn) -> list[tuple[dict, list[str]]]:
    """Return invalid event rows and auditable reasons without mutating data."""
    invalid: list[tuple[dict, list[str]]] = []
    for row in conn.execute("SELECT * FROM events ORDER BY rowid").fetchall():
        event = dict(row)
        reasons: list[str] = []
        academic_reason = academic_exclusion_reason(event.get("name", ""), "")
        if academic_reason:
            reasons.append(f"academic exclusion pattern: {academic_reason}")
        if str(event.get("event_id", "")).startswith("wiki_conf_"):
            reasons.append("legacy Wikipedia event id")

        if parse_event_date(event.get("dates")) is None:
            reasons.append("unknown or unparseable event date")

        if not is_us_location(event.get("location")):
            reasons.append(f"non-U.S. or unknown location: {event.get('location') or '<empty>'}")
        if str(event.get("region") or "US").upper() != "US":
            reasons.append(f"non-U.S. region: {event.get('region')}")

        for field, reason in PLACEHOLDER_REASONS.items():
            if _is_placeholder(event.get(field)):
                reasons.append(f"{reason} in {field}")

        if reasons:
            invalid.append((event, reasons))
    return invalid


def _validate_backup_path(database_path: Path, backup_path: Path) -> None:
    if backup_path.resolve() == database_path.resolve():
        raise ValueError("Backup path must be different from the database path")
    if backup_path.exists():
        raise FileExistsError(f"Refusing to overwrite existing backup: {backup_path}")


def apply_cleanup(database_path: Path, backup_path: Path) -> int:
    """Back up the database, delete invalid rows, and write audit entries."""
    _validate_backup_path(database_path, backup_path)
    backup_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(database_path, backup_path)

    db.DB_PATH = database_path
    db.init_db()
    conn = db.get_conn()
    try:
        invalid = find_invalid_events(conn)
        for event, reasons in invalid:
            event_id = event["event_id"]
            detail = "Cleanup deletion: " + "; ".join(reasons)
            db.log_change(conn, event_id, "event_removed_cleanup", detail)
            conn.execute("DELETE FROM speakers WHERE event_id = ?", (event_id,))
            conn.execute("DELETE FROM exhibitors WHERE event_id = ?", (event_id,))
            conn.execute("DELETE FROM events WHERE event_id = ?", (event_id,))
        conn.commit()
    finally:
        conn.close()
    return len(invalid)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default=str(db.DB_PATH), help="SQLite database path")
    parser.add_argument("--apply", action="store_true", help="Back up and delete invalid rows")
    parser.add_argument(
        "--backup",
        help="Required with --apply; destination for the pre-cleanup database backup",
    )
    args = parser.parse_args(argv)

    database_path = Path(args.db).expanduser().resolve()
    if not database_path.exists():
        parser.error(f"Database does not exist: {database_path}")
    db.DB_PATH = database_path
    db.init_db()
    with db.get_conn() as conn:
        invalid = find_invalid_events(conn)

    if not invalid:
        print("No invalid event rows found.")
        return 0

    print(f"Found {len(invalid)} invalid event row(s):")
    for event, reasons in invalid:
        print(f"- {event['event_id']}: {event['name']} — {'; '.join(reasons)}")

    if not args.apply:
        print("Dry run only. Re-run with --apply --backup /path/to/backup.db to delete them.")
        return 0
    if not args.backup:
        parser.error("--apply requires --backup /path/to/pre-cleanup.db")

    removed = apply_cleanup(database_path, Path(args.backup).expanduser().resolve())
    print(f"Removed {removed} row(s). Backup written to {args.backup}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
