# Event Hunter Claude Code instructions

This project is operated through the local `event-hunter` MCP server. Prefer
the MCP tools over shell commands when the user asks to interact with the
agent.

## Intent mapping

- “scan,” “refresh events,” or “update event data” → call
  `refresh_event_data()`.
- “find new conferences,” “discover events,” or “scan for new conferences” →
  call `discover_conferences()`.
- “open the dashboard” → call `open_dashboard()`.
- If the user asks to scan and open the dashboard, complete the data operation
  first, then call `open_dashboard()` so the displayed snapshot is current.

The dashboard and workbook are regenerated after refresh and discovery. Report
the returned output paths and use the dashboard counts as the authoritative
exported-row counts. Do not claim a scrape succeeded without a tool response.

Discovery is directory-backed and U.S.-only; it does not use Google, Bing,
Serper, Tavily, or Exa search APIs. The MCP server is local to the Mac running
Claude Code. Claude’s hosted website cannot execute this local server without
a separately deployed remote MCP service.
