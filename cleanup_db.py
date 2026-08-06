#!/usr/bin/env python3
"""Compatibility entrypoint for the bundled database cleanup command."""

import sys
from pathlib import Path


SCRAPER_ROOT = Path(__file__).resolve().parent / "scraper"
sys.path.insert(0, str(SCRAPER_ROOT))

from cleanup_db import main  # noqa: E402


if __name__ == "__main__":
    raise SystemExit(main())
