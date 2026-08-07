# Claude Code setup

This repository includes a local MCP bridge in `scraper/mcp_server.py`.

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

Claude Code will ask you to approve the project MCP server. The bridge exposes:

- database status, events, candidates, speakers, exhibitors, and recent changes
- one-shot refreshes of tracked event pages
- on-demand directory-backed conference discovery
- workbook export
- `open_dashboard()`, which regenerates and opens the read-only HTML snapshot

Discovery fetches the known directory URLs in `../config/discovery.yml`; it
does not require or use a Google/Bing/search-provider API key.

Example prompts:

- “Refresh the tracked event pages and export the workbook.”
- “Find new U.S. CPG packaging trade show candidates.”

The second prompt causes Claude to call `discover_conferences()`. Scheduled
refreshes never invoke this discovery tool. Discovery reads only the known
directory URLs in `config/discovery.yml`; it does not require or use a Google,
Bing, or other search-provider API key.

Both `discover_conferences()` and `refresh_event_data()` regenerate the
workbook and dashboard after the SQLite update. Ask Claude to “open the
dashboard” whenever you want the latest snapshot opened again. The local MCP
bridge opens the default browser on the same machine where Claude Code is
running; Claude’s hosted website cannot directly open a file on your Mac
without a separately configured local connector.

MCP does not schedule the scraper. Use an independent operating-system
scheduler, or run `python3 run.py --loop --interval 900` when a persistent
process is appropriate.
