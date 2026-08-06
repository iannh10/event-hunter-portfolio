"""Compatibility copy of the portable web-search event aggregator."""

from __future__ import annotations

from pathlib import Path


# Keep the original root-level workflow aligned with the portable scraper.
# The canonical implementation is loaded from the bundled scraper when this
# compatibility module is imported by root-level commands.
_portable_path = Path(__file__).resolve().parents[1] / "scraper" / "adapters" / "web_search_aggregator.py"
_source = _portable_path.read_text(encoding="utf-8")
exec(compile(_source, str(_portable_path), "exec"), globals(), globals())
