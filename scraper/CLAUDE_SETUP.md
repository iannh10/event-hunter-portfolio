# Claude Code setup

This repository includes a local stdio MCP bridge in `scraper/mcp_server.py`.

Install the requirements in the same Python environment used by the scraper:

```bash
python3 -m pip install -r requirements.txt
```

Create the ignored local configuration from the portable example:

```bash
cp .mcp.json.example .mcp.json
claude mcp list
claude
```

Claude Code will ask you to approve the project MCP server. The local stdio
bridge exposes:

- database status, events, candidates, speakers, exhibitors, and recent changes
- asynchronous scans of tracked pages and directory-backed discovery
- workbook export
- `get_dashboard_url()`, which returns the configured hosted dashboard URL

Discovery fetches the known directory URLs in `../config/discovery.yml`; it
does not require or use a Google/Bing/search-provider API key.

Example prompts:

- “Start a scan of the tracked event pages, poll until it completes, and report the status.”
- “Start a discovery scan for new U.S. CPG packaging trade show candidates, then report the job status.”

The second prompt causes Claude to call `start_scan(with_aggregators=true)`.
Scheduled refreshes never invoke this discovery mode. Discovery reads only the
known directory URLs in `config/discovery.yml`; it does not require or use a
Google, Bing, or other search-provider API key.

Completed scans regenerate the workbook and dashboard after the SQLite update.
Ask Claude for the dashboard URL whenever you want the latest hosted snapshot.
The local MCP bridge and remote HTTP deployment share the same tool contract;
the remote deployment is the path for claude.ai custom connectors.

MCP does not schedule the scraper. Use an independent scheduler for recurring
scans. The remote service persists job rows in SQLite, but Render's free tier
can still spin down and terminate an in-flight background worker.
