#!/usr/bin/env python3
"""Compatibility entrypoint for the bundled database cleanup command."""

import importlib.util
from pathlib import Path


SCRAPER_ROOT = Path(__file__).resolve().parent / "scraper"
_SPEC = importlib.util.spec_from_file_location(
    "_event_hunter_cleanup_db",
    SCRAPER_ROOT / "cleanup_db.py",
)
if _SPEC is None or _SPEC.loader is None:
    raise ImportError("Unable to load the bundled cleanup command")
_MODULE = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MODULE)
main = _MODULE.main
find_invalid_events = _MODULE.find_invalid_events
apply_cleanup = _MODULE.apply_cleanup


if __name__ == "__main__":
    raise SystemExit(main())
