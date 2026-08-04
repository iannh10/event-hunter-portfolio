#!/usr/bin/env python3
"""Run the existing Event Hunter MCP tools over Streamable HTTP.

This is a local remote-style endpoint for testing. Do not expose it to the
public internet without authentication and HTTPS.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent
SCRAPER_ROOT = Path(
    os.getenv("EVENT_HUNTER_SCRAPER_ROOT", str(PROJECT_ROOT / "scraper"))
).expanduser().resolve()
sys.path.insert(0, str(SCRAPER_ROOT))

from mcp_server import create_server  # noqa: E402


def main() -> None:
    server = create_server()
    server.settings.host = os.getenv("MCP_HOST", "127.0.0.1")
    server.settings.port = int(os.getenv("MCP_PORT", os.getenv("PORT", "8787")))
    server.settings.streamable_http_path = os.getenv("MCP_PATH", "/mcp")
    server.settings.stateless_http = True
    print(
        f"Event Hunter remote MCP endpoint: "
        f"http://{server.settings.host}:{server.settings.port}{server.settings.streamable_http_path}",
        flush=True,
    )
    server.run(transport="streamable-http")


if __name__ == "__main__":
    main()
