#!/usr/bin/env python3
"""Build a portable ZIP handoff containing code and the current local snapshot."""

from __future__ import annotations

import subprocess
import sys
import zipfile
from datetime import datetime
from pathlib import Path

import generate_dashboard
import export_xlsx


BASE_DIR = Path(__file__).resolve().parent


def _tracked_files() -> list[Path]:
    try:
        result = subprocess.run(
            ["git", "ls-files"],
            cwd=BASE_DIR,
            check=True,
            capture_output=True,
            text=True,
        )
        paths = [BASE_DIR / line for line in result.stdout.splitlines() if line]
    except (OSError, subprocess.CalledProcessError):
        paths = [
            path
            for path in BASE_DIR.rglob("*")
            if path.is_file() and ".git" not in path.parts
        ]

    explicit = [
        BASE_DIR / "CLAUDE.md",
        BASE_DIR / "db" / "conferences.db",
        BASE_DIR / "Event Hunter.xlsx",
        BASE_DIR / "dashboard.html",
        BASE_DIR / "HANDOFF_FOR_SIARA.md",
        BASE_DIR / "prepare_handoff.py",
        BASE_DIR / "setup_claude.command",
        BASE_DIR / "start_claude.command",
        BASE_DIR / ".claude" / "commands" / "scan.md",
        BASE_DIR / ".claude" / "commands" / "discover.md",
        BASE_DIR / ".claude" / "commands" / "dashboard.md",
    ]
    combined = {path for path in paths + explicit if path.is_file()}
    return sorted(
        path
        for path in combined
        if (
            ".git" not in path.parts
            and ".venv" not in path.parts
            and "__pycache__" not in path.parts
            and (not path.name.startswith(".") or path.name == ".mcp.json.example")
        )
    )


def build_handoff(output_path: str | Path | None = None) -> Path:
    """Refresh the snapshot and package the project for another Mac."""
    database_path = BASE_DIR / "db" / "conferences.db"
    if not database_path.is_file():
        raise FileNotFoundError(
            "No local database snapshot found at db/conferences.db. "
            "Run the scraper once before building a handoff ZIP."
        )
    export_xlsx.export(str(BASE_DIR / "Event Hunter.xlsx"))
    generate_dashboard.generate_dashboard(BASE_DIR / "dashboard.html")

    destination = (
        Path(output_path).expanduser().resolve()
        if output_path
        else BASE_DIR.parent / f"event-hunter-handoff-{datetime.now():%Y%m%d}.zip"
    )
    destination.parent.mkdir(parents=True, exist_ok=True)
    root_name = BASE_DIR.name
    with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in _tracked_files():
            archive.write(path, Path(root_name) / path.relative_to(BASE_DIR))
    return destination


if __name__ == "__main__":
    output = sys.argv[1] if len(sys.argv) > 1 else None
    print(build_handoff(output))
