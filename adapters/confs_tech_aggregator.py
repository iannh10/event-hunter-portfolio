"""Compatibility copy of the canonical directory discovery adapter."""

from pathlib import Path


_portable_path = Path(__file__).resolve().parents[1] / "scraper" / "adapters" / "confs_tech_aggregator.py"
_source = _portable_path.read_text(encoding="utf-8")
_original_file = globals().get("__file__")
globals()["__file__"] = str(_portable_path)
exec(compile(_source, str(_portable_path), "exec"), globals(), globals())
if _original_file:
    globals()["__file__"] = _original_file
