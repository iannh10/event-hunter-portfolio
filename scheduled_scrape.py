#!/usr/bin/env python3
"""Trigger one scraper run through the Render web service.

Render Cron Jobs cannot access another service's persistent disk. The cron
job therefore calls the web service, which runs the scraper against the same
database the dashboard reads.
"""

from __future__ import annotations

import os
import sys

import requests


def main() -> int:
    hostport = os.environ.get("EVENT_HUNTER_API_URL", "").strip()
    if not hostport:
        print("EVENT_HUNTER_API_URL is not configured", file=sys.stderr)
        return 2

    base_url = hostport.rstrip("/")
    if not base_url.startswith(("http://", "https://")):
        base_url = f"http://{base_url}"

    token = os.environ.get("EVENT_HUNTER_SCHEDULE_TOKEN", "").strip()
    if not token:
        print("EVENT_HUNTER_SCHEDULE_TOKEN is not configured", file=sys.stderr)
        return 2

    include_discovery = os.environ.get(
        "EVENT_HUNTER_INCLUDE_DISCOVERY", "false"
    ).strip().casefold() in {"1", "true", "yes", "on"}

    response = requests.post(
        f"{base_url}/api/scheduled-scrape",
        headers={"X-Event-Hunter-Token": token},
        json={"includeDiscovery": include_discovery},
        timeout=60 * 20,
    )
    response.raise_for_status()
    payload = response.json()
    if not payload.get("ok"):
        raise RuntimeError(payload.get("error", "Scheduled scrape failed"))

    print(payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
