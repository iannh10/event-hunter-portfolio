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
Return the dashboard URL.
```

After setup, these shortcuts are also available inside Claude Code:

```text
/scan
/discover
/dashboard
```

`/scan` starts a tracked-event scan, `/discover` starts a directory-backed
discovery scan, and `/dashboard` returns the latest workbook-backed dashboard
URL. Each scan runs asynchronously; Claude should poll its job status before
reporting completion.

```text
Start a tracked-event scan, wait for completion, export the workbook, and return the dashboard URL.
```

```text
Start a discovery scan for new U.S. marketing, retail, and CPG conferences, wait for completion, and return the dashboard URL.
```

The local scraper writes its SQLite database, `Event Hunter.xlsx`, and
`dashboard.html` inside the project folder. A Render deployment writes these
to its persistent `/data` disk and returns the configured `DASHBOARD_URL`.
On the hosted dashboard, use **Download Excel** to download the latest workbook;
the browser will prompt for the configured Event Hunter credentials.

## What this is—and is not

This package supports both local Claude Code (stdio) and claude.ai (remote
HTTPS Streamable HTTP). For claude.ai, deploy the Docker service from
`render.yaml`, set `MCP_TOKEN`, `MCP_PUBLIC_URL`, `MCP_OAUTH_USERNAME`,
`MCP_OAUTH_PASSWORD`, and `DASHBOARD_URL`, then add the public `/mcp` URL as a
custom connector. Claude completes the MCP OAuth flow through the Event Hunter
sign-in page. OAuth state is stored in the SQLite database on Render's `/data`
disk.

## Troubleshooting

- If Claude uses the wrong project, close that session and start Claude from
  the folder containing `start_claude.command`.
- Run `claude mcp list` from the project folder. It should show
  `event-hunter` as connected.
- If macOS blocks a script, right-click it, choose Open, and confirm. A manual
  fallback is `chmod +x setup_claude.command start_claude.command` from the
  project folder.
