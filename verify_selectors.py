#!/usr/bin/env python3
"""
Run this FIRST, before trusting any adapter's scrape() output, especially
for cmworld.py, shoptalk_fall.py, and martech_conf.py -- their selectors
are documented as unverified guesses based on research, not live DOM
inspection.

Usage:
    python3 verify_selectors.py cmworld_2026
    python3 verify_selectors.py shoptalk_fall_2026
    python3 verify_selectors.py martech_conf_sept_2026

This fetches the live page (rendering JS if the adapter says to), saves
the raw HTML to debug_html/<event_id>.html so you can open it in a
browser's "view source" or search it for the actual class names around
a speaker's name, then prints how many elements a few common selector
guesses currently match -- 0 matches means the guess is wrong and the
adapter's scrape() needs updating.
"""
import sys
from pathlib import Path

import fetcher
from adapters import REGISTRY

DEBUG_DIR = Path(__file__).parent / "debug_html"


def main(event_id: str):
    match = next((m for m in REGISTRY if m[0].event_id == event_id), None)
    if not match:
        print(f"Unknown event_id '{event_id}'. Known ids:")
        for meta, _ in REGISTRY:
            print(f"  {meta.event_id}")
        return

    meta, _ = match
    if not meta.speaker_source_url:
        print(f"{event_id} has no speaker_source_url set yet -- nothing to fetch.")
        return

    print(f"Fetching {meta.speaker_source_url} (render={meta.render})...")
    html = fetcher.fetch(meta.speaker_source_url, render=meta.render, wait_selector=meta.wait_selector)

    DEBUG_DIR.mkdir(exist_ok=True)
    out_path = DEBUG_DIR / f"{event_id}.html"
    out_path.write_text(html, encoding="utf-8")
    print(f"Saved raw HTML to {out_path} -- open it and search for a known speaker name "
          f"(e.g. one from the spreadsheet) to find the real class names around it.")

    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "html.parser")

    guesses = ["[class*='speaker']", "[class*='session']", "[class*='name']",
               "[class*='title']", "[class*='company']", "h3", "h4"]
    print("\nQuick selector match counts (0 = guess is wrong, adjust the adapter):")
    for g in guesses:
        n = len(soup.select(g))
        print(f"  {g:30s} -> {n} matches")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python3 verify_selectors.py <event_id>")
        sys.exit(1)
    main(sys.argv[1])
