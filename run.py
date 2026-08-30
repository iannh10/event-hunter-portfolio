#!/usr/bin/env python3
"""
Daily orchestrator. Run this once a day (manually, via cron, or later via
N8N's Execute Command / schedule trigger node).

For each registered event:
  1. Skip speaker scraping if no speaker_source_url is set yet (event
     metadata still gets logged/tracked).
  2. Fetch the speaker page (static or rendered, per adapter config).
  3. Compare page content hash against last run -- skip the parse if
     nothing changed at the byte level (saves work, avoids false diffs).
  4. If changed: parse speakers, reconcile against DB, log additions/
     removals.
  5. Always upsert event-level metadata (dates/location/status) so a
     manual edit to an adapter's EventMeta gets picked up next run.

Trade-show company directories run in a separate exhibitor pass. Their
records are stored in the exhibitors table and exported to the Exhibitor
Leads sheet; they are not forced into the speaker table.

Exit code is 0 even if individual sites fail -- a single broken adapter
should never take down the whole daily run. Failures are logged to
change_log with change_type='fetch_error' so they show up in review,
not silently swallowed.

Usage:
  python3 run.py            # single refresh of tracked events
  python3 run.py --loop     # continuous hourly refresh
  python3 run.py --loop --interval 1800  # refresh every 30 minutes

Directory discovery is intentionally separate and must be invoked on demand.
It fetches only the known directory URLs in config/discovery.yml.
"""
import os
import sys
import time
import argparse
import logging
from pathlib import Path
from urllib.parse import urlparse
from datetime import datetime, timezone, timedelta

import db
import fetcher
from adapters import REGISTRY, AGGREGATOR_REGISTRY, EXHIBITOR_REGISTRY
from event_validation import matches_target_states, validate_event_metadata
from run_lock import JobAlreadyRunning, acquire_run_lock

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("scraper.run")

BASE_DIR = Path(__file__).resolve().parent
EXPORT_PATH = Path(os.getenv("EXPORT_PATH", str(BASE_DIR / "Event Hunter.xlsx"))).expanduser()
DEFAULT_INTERVAL_SECONDS = 3600  # 1 hour


def metadata_dict(event_meta):
    return {
        "event_id": event_meta.event_id,
        "name": event_meta.name,
        "dates": event_meta.dates,
        "location": event_meta.location,
        "focus_area": event_meta.focus_area,
        "est_attendees": event_meta.est_attendees,
        "lineup_status": event_meta.lineup_status,
        "speaker_source_url": event_meta.speaker_source_url,
        "event_url": event_meta.event_url,
        "notes": event_meta.notes,
        "region": event_meta.region,
        "directory_type": event_meta.directory_type,
        "directory_source_url": event_meta.directory_source_url,
        "industry": event_meta.industry,
    }


def _run_aggregators(profile_id: str | None = None):
    """Fetch configured directory pages and add verified event candidates."""
    db.init_db()
    conn = db.get_conn()
    profile = db.get_targeting_profile(profile_id) if profile_id else None
    if profile_id and profile is None:
        conn.close()
        raise ValueError(f"Unknown targeting profile: {profile_id}")
    summary = {
        "checked": 0,
        "fetched": 0,
        "errors": 0,
        "candidates": 0,
        "new": 0,
        "refreshed": 0,
        "skipped_invalid": 0,
        "skipped_profile": 0,
        "empty_sources": 0,
    }

    logger.info("=== Running Aggregators ===")
    for agg_meta, scrape_fn in AGGREGATOR_REGISTRY:
        if profile and not db.targeting_profile_matches_industry(profile, agg_meta.industry):
            continue
        source_urls = tuple(getattr(agg_meta, "source_urls", ()) or ())
        if not source_urls and getattr(agg_meta, "source_url", ""):
            source_urls = (agg_meta.source_url,)
        if not source_urls:
            logger.error(f"[{agg_meta.aggregator_id}] no directory source URLs configured")
            summary["errors"] += 1
            continue

        for source_url in source_urls:
            summary["checked"] += 1
            logger.info(f"Checking directory: {agg_meta.name} ({source_url})")

            try:
                if agg_meta.fetch_fn:
                    payload = agg_meta.fetch_fn()
                else:
                    domain = urlparse(source_url).netloc
                    fetcher.polite_delay(domain)
                    payload = fetcher.fetch(
                        source_url,
                        render=agg_meta.render,
                        wait_selector=agg_meta.wait_selector,
                    )
                summary["fetched"] += 1
            except Exception as e:
                logger.error(f"[{agg_meta.aggregator_id}] fetch failed for {source_url}: {e}")
                summary["errors"] += 1
                continue

            try:
                new_events = scrape_fn(payload, source_url)
            except Exception as e:
                logger.error(f"[{agg_meta.aggregator_id}] parse failed for {source_url}: {e}")
                summary["errors"] += 1
                continue

            if not new_events:
                summary["empty_sources"] += 1
                logger.warning(
                    "[%s] parsed zero candidates from %s; review the source markup or availability",
                    agg_meta.aggregator_id,
                    source_url,
                )

            # Upsert the discovered events.
            new_count = 0
            refreshed_count = 0
            for event_meta in new_events:
                event_dict = metadata_dict(event_meta)
                if profile and (
                    not db.targeting_profile_matches_industry(profile, event_meta.industry)
                    or not matches_target_states(event_dict.get("location"), profile.get("target_states"))
                    or not db.targeting_profile_matches_event(profile, event_dict)
                ):
                    summary["skipped_profile"] += 1
                    continue
                quality_errors = validate_event_metadata(event_dict, require_future=True)
                if quality_errors:
                    logger.warning(
                        "[%s] rejected by ingestion validation: %s",
                        event_meta.event_id,
                        "; ".join(quality_errors),
                    )
                    summary["skipped_invalid"] += 1
                    continue
                existing = conn.execute(
                    "SELECT 1 FROM events WHERE event_id = ?",
                    (event_meta.event_id,),
                ).fetchone()
                db.upsert_event(conn, event_dict)
                if existing is None:
                    new_count += 1
                else:
                    refreshed_count += 1

            summary["candidates"] += len(new_events)
            summary["new"] += new_count
            summary["refreshed"] += refreshed_count
            conn.commit()
            logger.info(
                f"[{agg_meta.aggregator_id}] {source_url}: candidates={len(new_events)}, "
                f"new={new_count}, refreshed={refreshed_count}."
            )

    conn.close()
    logger.info("=== Aggregators Complete ===")
    return summary


def run_aggregators(profile_id: str | None = None):
    """Run directory discovery while preventing overlapping jobs."""
    with acquire_run_lock():
        return _run_aggregators(profile_id)


def run_exhibitor_sources(profile_id: str | None = None):
    """Fetch and reconcile public company directories separately from speakers."""
    db.init_db()
    conn = db.get_conn()
    profile = db.get_targeting_profile(profile_id) if profile_id else None
    if profile_id and profile is None:
        conn.close()
        raise ValueError(f"Unknown targeting profile: {profile_id}")
    summary = {"checked": 0, "changed": 0, "skipped_no_url": 0, "errors": 0}

    logger.info("=== Running Exhibitor Directories ===")
    for event_meta, scrape_fn in EXHIBITOR_REGISTRY:
        if profile and (
            not db.targeting_profile_matches_industry(profile, event_meta.industry)
            or not matches_target_states(
                metadata_dict(event_meta).get("location"), profile.get("target_states")
            )
            or not db.targeting_profile_matches_event(profile, metadata_dict(event_meta))
        ):
            continue
        summary["checked"] += 1
        source_url = event_meta.directory_source_url
        if not source_url:
            logger.info(f"[{event_meta.event_id}] exhibitor directory not published yet, skipping")
            summary["skipped_no_url"] += 1
            continue

        domain = urlparse(source_url).netloc
        fetcher.polite_delay(domain)
        try:
            html = fetcher.fetch(
                source_url,
                render=event_meta.render,
                wait_selector=event_meta.wait_selector,
            )
        except fetcher.FetchError as e:
            logger.error(f"[{event_meta.event_id}] exhibitor directory fetch failed: {e}")
            db.log_change(conn, event_meta.event_id, "fetch_error", f"exhibitor directory: {e}")
            summary["errors"] += 1
            conn.commit()
            continue

        new_hash = fetcher.content_hash(html)
        old_hash = db.get_cached_hash(conn, source_url)
        if new_hash == old_hash:
            logger.info(f"[{event_meta.event_id}] exhibitor directory unchanged (hash match), skipping parse")
            continue

        logger.info(f"[{event_meta.event_id}] directory changed, parsing exhibitors")
        try:
            exhibitors = scrape_fn(html, source_url)
        except Exception as e:
            logger.error(f"[{event_meta.event_id}] exhibitor parse failed: {e}")
            db.log_change(conn, event_meta.event_id, "fetch_error", f"exhibitor parse error: {e}")
            summary["errors"] += 1
            conn.commit()
            continue

        if exhibitors:
            db.upsert_exhibitors(conn, event_meta.event_id, exhibitors, source_url)
            db.set_cached_hash(conn, source_url, new_hash)
            summary["changed"] += 1
            logger.info(f"[{event_meta.event_id}] reconciled {len(exhibitors)} exhibitors")
        else:
            logger.warning(
                f"[{event_meta.event_id}] directory loaded but 0 exhibitors parsed; "
                "hash not updated so the next run will retry"
            )
        conn.commit()

    conn.close()
    logger.info(
        f"Exhibitor run complete. Checked: {summary['checked']}, "
        f"Changed: {summary['changed']}, Errors: {summary['errors']}, "
        f"Skipped (directory unavailable): {summary['skipped_no_url']}"
    )
    return summary


def _run_once(profile_id: str | None = None):
    """Refresh only conferences already registered in the project."""
    db.init_db()
    conn = db.get_conn()
    profile = db.get_targeting_profile(profile_id) if profile_id else None
    if profile_id and profile is None:
        conn.close()
        raise ValueError(f"Unknown targeting profile: {profile_id}")

    summary = {
        "checked": 0,
        "changed": 0,
        "errors": 0,
        "skipped_no_url": 0,
        "skipped_invalid": 0,
        "skipped_profile": 0,
    }

    for event_meta, scrape_fn in REGISTRY:
        summary["checked"] += 1
        event_dict = metadata_dict(event_meta)
        if profile and (
            not db.targeting_profile_matches_industry(profile, event_meta.industry)
            or not matches_target_states(event_dict.get("location"), profile.get("target_states"))
            or not db.targeting_profile_matches_event(profile, event_dict)
        ):
            summary["skipped_profile"] += 1
            continue
        quality_errors = validate_event_metadata(event_dict)
        if quality_errors:
            logger.warning(
                "[%s] skipped invalid event metadata: %s",
                event_meta.event_id,
                "; ".join(quality_errors),
            )
            summary["skipped_invalid"] += 1
            continue
        db.upsert_event(conn, event_dict)
        conn.commit()

        if not event_meta.speaker_source_url:
            logger.info(f"[{event_meta.event_id}] no speaker_source_url set yet, skipping speaker scrape")
            summary["skipped_no_url"] += 1
            continue

        domain = urlparse(event_meta.speaker_source_url).netloc
        fetcher.polite_delay(domain)

        try:
            html = fetcher.fetch(
                event_meta.speaker_source_url,
                render=event_meta.render,
                wait_selector=event_meta.wait_selector,
            )
        except fetcher.FetchError as e:
            logger.error(f"[{event_meta.event_id}] fetch failed: {e}")
            db.log_change(conn, event_meta.event_id, "fetch_error", str(e))
            conn.commit()
            summary["errors"] += 1
            continue

        new_hash = fetcher.content_hash(html)
        old_hash = db.get_cached_hash(conn, event_meta.speaker_source_url)

        if new_hash == old_hash:
            logger.info(f"[{event_meta.event_id}] no change detected (hash match), skipping parse")
            continue

        logger.info(f"[{event_meta.event_id}] page changed, parsing speakers")
        try:
            speakers = scrape_fn(html)
        except Exception as e:
            logger.error(f"[{event_meta.event_id}] parse failed: {e}")
            db.log_change(conn, event_meta.event_id, "fetch_error", f"parse error: {e}")
            conn.commit()
            summary["errors"] += 1
            continue

        if speakers:
            db.upsert_speakers(conn, event_meta.event_id, speakers, event_meta.speaker_source_url)
            db.set_cached_hash(conn, event_meta.speaker_source_url, new_hash)
            summary["changed"] += 1
        else:
            logger.warning(
                f"[{event_meta.event_id}] page changed but 0 speakers parsed "
                f"-- selectors likely need updating, see adapter docstring. "
                f"Hash NOT updated so the next run will retry parsing."
            )
        conn.commit()

    conn.close()

    exhibitor_summary = run_exhibitor_sources(profile_id)
    summary["exhibitors_checked"] = exhibitor_summary["checked"]
    summary["exhibitors_changed"] = exhibitor_summary["changed"]
    summary["exhibitor_errors"] = exhibitor_summary["errors"]
    summary["exhibitors_skipped_no_url"] = exhibitor_summary["skipped_no_url"]

    logger.info(
        f"Run complete. Checked: {summary['checked']}, "
        f"Changed: {summary['changed']}, Errors: {summary['errors']}, "
        f"Skipped (no speaker URL yet): {summary['skipped_no_url']}, "
        f"Exhibitor directories changed: {summary['exhibitors_changed']}"
    )
    return summary


def run_once(profile_id: str | None = None):
    """Refresh tracked events while preventing overlapping jobs."""
    with acquire_run_lock():
        return _run_once(profile_id)


def export_xlsx():
    """Trigger Excel export after a scrape cycle."""
    try:
        import export_xlsx
        export_xlsx.export(str(EXPORT_PATH))
        logger.info("Excel export complete.")
        import generate_dashboard
        dashboard_path = generate_dashboard.generate_dashboard()
        logger.info("Dashboard snapshot refreshed at %s.", dashboard_path)
    except Exception as e:
        logger.error(f"Artifact refresh failed: {e}")


def run_loop(interval: int):
    """Run scrape + export in a loop with a fixed interval between cycles."""
    cycle = 0
    while True:
        cycle += 1
        logger.info(f"=== Loop cycle {cycle} starting ===")
        try:
            run_once()
            export_xlsx()
        except JobAlreadyRunning as exc:
            logger.warning("Skipping cycle because another job owns the lock: %s", exc)

        next_run = datetime.now(timezone.utc) + timedelta(seconds=interval)
        logger.info(
            f"=== Cycle {cycle} done. Sleeping {interval}s. "
            f"Next run at {next_run.strftime('%Y-%m-%d %H:%M:%S UTC')} ==="
        )
        try:
            time.sleep(interval)
        except KeyboardInterrupt:
            logger.info("Loop interrupted by user. Exiting.")
            break


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Conference speaker scraper")
    parser.add_argument(
        "--loop", action="store_true",
        help="Run continuously with a fixed interval between cycles"
    )
    parser.add_argument(
        "--interval", type=int, default=DEFAULT_INTERVAL_SECONDS,
        help=f"Seconds between cycles when --loop is active (default: {DEFAULT_INTERVAL_SECONDS})"
    )
    args = parser.parse_args()

    db.init_db()

    try:
        if args.loop:
            run_loop(args.interval)
        else:
            result = run_once()
            export_xlsx()
    except JobAlreadyRunning as exc:
        logger.error("Scraper did not start: %s", exc)
        sys.exit(2)
    sys.exit(0)
