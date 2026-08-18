# Event Hunter Claude Code instructions

This project is operated through the local `event-hunter` MCP server. Prefer
the MCP tools over shell commands when the user asks to interact with the
agent.

## Intent mapping

- “scan,” “refresh events,” or “update event data” → call
  `start_scan(with_aggregators=false)`, then poll `get_scan_status(job_id)`.
- “find new conferences,” “discover events,” or “scan for new conferences” →
  call `start_scan(with_aggregators=true)`, then poll `get_scan_status(job_id)`.
- “open the dashboard” → call `get_dashboard_url()` and return the URL.
- If the user asks to scan and open the dashboard, wait for the scan to reach
  `complete` first, then call `get_dashboard_url()` so the displayed snapshot
  is current.

The dashboard and workbook are regenerated after a completed scan. Report the
job status and use the dashboard counts as the authoritative exported-row
counts. Do not claim a scrape succeeded without a completed job response.

Discovery is directory-backed and U.S.-only; it does not use Google, Bing,
Serper, Tavily, or Exa search APIs. Local Claude Code uses stdio. claude.ai
uses the separately deployed HTTPS Streamable HTTP service and its bearer
token.
