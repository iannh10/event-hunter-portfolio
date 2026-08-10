#!/bin/zsh
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$PROJECT_DIR"

if ! command -v claude >/dev/null 2>&1; then
  echo "Claude Code is not installed or is not on PATH. Install it, then double-click this file again."
  read -r "REPLY?Press Return to close..."
  exit 1
fi

if [[ ! -f "$PROJECT_DIR/.mcp.json" ]]; then
  echo "Run setup_claude.command first so the local MCP configuration is created."
  read -r "REPLY?Press Return to close..."
  exit 1
fi

exec claude
