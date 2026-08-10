# Event Hunter handoff for Siara

This package is designed for Claude Code on a Mac. It does not require a
Google, Bing, Serper, Tavily, or Exa API key.

## First launch

1. Unzip the folder onto the Desktop.
2. Double-click `setup_claude.command` and wait for it to finish. It creates a
   local Python environment, installs the scraper dependencies and Chromium,
   and creates the local Claude Code MCP configuration.
3. Double-click `start_claude.command`.
4. Approve the `event-hunter` MCP server if Claude Code asks.

The setup scripts remove the need to manually `cd` into the project or type
the Python and Playwright commands.

## Prompts to use in Claude Code

```text
Open the dashboard.
```

After setup, these shortcuts are also available inside Claude Code:

```text
/scan
/discover
/dashboard
```

`/scan` refreshes tracked event pages, `/discover` searches the configured
marketing and CPG directories for new candidates, and `/dashboard` opens the
latest workbook-backed dashboard.

```text
Refresh the tracked event data, export the workbook, and open the dashboard.
```

```text
Discover new U.S. marketing, retail, and CPG conferences, export the workbook, and open the dashboard.
```

The scraper writes its local SQLite database, `Event Hunter.xlsx`, and
`dashboard.html` inside the project folder. The dashboard displays the counts
from the same exported data state.

## What this is—and is not

This is a local Claude Code integration. The MCP bridge runs on the same Mac
as Claude Code and can open the local dashboard in that Mac's default browser.
Claude's hosted website cannot execute this local Python process or open a
local file directly. Supporting the hosted website would require deploying a
remote, authenticated MCP server over HTTPS.

## Troubleshooting

- If Claude uses the wrong project, close that session and start Claude from
  the folder containing `start_claude.command`.
- Run `claude mcp list` from the project folder. It should show
  `event-hunter` as connected.
- If macOS blocks a script, right-click it, choose Open, and confirm. A manual
  fallback is `chmod +x setup_claude.command start_claude.command` from the
  project folder.
