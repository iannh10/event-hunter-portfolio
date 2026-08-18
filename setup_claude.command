#!/bin/zsh
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "$0")" && pwd)"
PYTHON_BIN="$PROJECT_DIR/.venv/bin/python3"
MCP_CONFIG="$PROJECT_DIR/.mcp.json"

cd "$PROJECT_DIR"

if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3 is required. Install it from https://www.python.org/downloads/macos/ and run this setup again."
  read -r "REPLY?Press Return to close..."
  exit 1
fi

echo "Setting up Event Hunter for Claude Code..."
python3 -m venv .venv
"$PYTHON_BIN" -m pip install --upgrade pip
"$PYTHON_BIN" -m pip install -r requirements.txt
"$PYTHON_BIN" -m playwright install chromium

"$PYTHON_BIN" - "$MCP_CONFIG" "$PROJECT_DIR" <<'PY'
import json
import pathlib
import sys

config_path = pathlib.Path(sys.argv[1])
project_dir = pathlib.Path(sys.argv[2])
config_path.write_text(
    json.dumps(
        {
            "mcpServers": {
                "event-hunter": {
                    "command": str(project_dir / ".venv" / "bin" / "python3"),
                    "args": ["scraper/mcp_server.py"],
                    "env": {"MCP_TRANSPORT": "stdio"},
                }
            }
        },
        indent=2,
    )
    + "\n",
    encoding="utf-8",
)
PY

"$PYTHON_BIN" generate_dashboard.py

echo
echo "Setup complete. Double-click start_claude.command to open Claude Code."
echo "Inside Claude Code, try: Return the dashboard URL."
read -r "REPLY?Press Return to close..."
