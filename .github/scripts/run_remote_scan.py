#!/usr/bin/env python3
"""Trigger and monitor one scan through the deployed Event Hunter MCP server."""

from __future__ import annotations

import json
import os
import time
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


MCP_PROTOCOL_VERSION = "2025-03-26"
POLL_SECONDS = 15
TIMEOUT_SECONDS = 18 * 60


def _mcp_endpoint() -> str:
    value = os.environ.get("MCP_URL", "").strip().rstrip("/")
    if not value:
        raise RuntimeError("EVENT_HUNTER_MCP_URL is not configured")
    return value if value.endswith("/mcp") else f"{value}/mcp"


def _token() -> str:
    value = os.environ.get("MCP_TOKEN", "").strip()
    if not value:
        raise RuntimeError("EVENT_HUNTER_MCP_TOKEN is not configured")
    return value


def _response_payload(body: bytes) -> dict[str, Any]:
    """Read either a JSON response or a single-event SSE response."""
    text = body.decode("utf-8", "replace").strip()
    if not text:
        return {}
    if text.startswith("data:"):
        data_lines = [line[5:].strip() for line in text.splitlines() if line.startswith("data:")]
        text = data_lines[-1] if data_lines else "{}"
    return json.loads(text)


class McpClient:
    def __init__(self) -> None:
        self.endpoint = _mcp_endpoint()
        self.token = _token()
        self.request_id = 0
        self.session_id = ""

    def request(
        self,
        method: str,
        params: dict[str, Any] | None = None,
        *,
        notification: bool = False,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "jsonrpc": "2.0",
            "method": method,
        }
        if not notification:
            self.request_id += 1
            payload["id"] = self.request_id
        if params is not None:
            payload["params"] = params
        request = Request(
            self.endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Accept": "application/json, text/event-stream",
                "Authorization": f"Bearer {self.token}",
                "Content-Type": "application/json",
                "MCP-Protocol-Version": MCP_PROTOCOL_VERSION,
                **({"Mcp-Session-Id": self.session_id} if self.session_id else {}),
            },
            method="POST",
        )
        try:
            with urlopen(request, timeout=90) as response:
                session_id = response.headers.get("Mcp-Session-Id")
                if session_id:
                    self.session_id = session_id
                return _response_payload(response.read())
        except HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")
            raise RuntimeError(f"MCP request {method} failed with HTTP {exc.code}: {detail}") from exc
        except URLError as exc:
            raise RuntimeError(f"MCP request {method} failed: {exc.reason}") from exc

    def tool(self, name: str, arguments: dict[str, Any] | None = None) -> Any:
        response = self.request("tools/call", {"name": name, "arguments": arguments or {}})
        if "error" in response:
            raise RuntimeError(json.dumps(response["error"]))
        content = response.get("result", {}).get("content", [])
        for item in content:
            if item.get("type") == "text":
                return json.loads(item["text"])
        raise RuntimeError(f"MCP tool {name} returned no text content")


def main() -> None:
    client = McpClient()
    client.request(
        "initialize",
        {
            "protocolVersion": MCP_PROTOCOL_VERSION,
            "capabilities": {},
            "clientInfo": {"name": "event-hunter-github-actions", "version": "1.0"},
        },
    )
    client.request("notifications/initialized", notification=True)
    with_aggregators = os.environ.get("WITH_AGGREGATORS", "false").strip().lower() == "true"
    started = client.tool("start_scan", {"with_aggregators": with_aggregators})
    job_id = started.get("job_id")
    if not job_id:
        raise RuntimeError(f"start_scan returned no job ID: {started}")
    print(f"Started Event Hunter scan {job_id} (with_aggregators={with_aggregators})")

    deadline = time.monotonic() + TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        status = client.tool("get_scan_status", {"job_id": job_id})
        state = status.get("status")
        print(f"Scan {job_id}: {state} ({status.get('events_found', 0)} events found)")
        if state == "complete":
            return
        if state in {"failed", "not_found"}:
            raise RuntimeError(f"Scan {job_id} ended with status {state}: {status.get('error')}")
        time.sleep(POLL_SECONDS)
    raise TimeoutError(f"Scan {job_id} did not finish within {TIMEOUT_SECONDS // 60} minutes")


if __name__ == "__main__":
    main()
