# Claude Code setup

This repository includes a local MCP bridge in `mcp_server.py`.

Install the requirements in the same Python environment used by the scraper:

```bash
python3 -m pip install -r requirements.txt
```

The project includes `.mcp.json`. From this project directory, verify it with:

```bash
claude mcp list
claude
```

Claude Code will ask you to approve the project MCP server. The bridge exposes:

- database status, events, candidates, speakers, exhibitors, and recent changes
- one-shot refreshes of tracked event pages
- on-demand directory-backed conference discovery
- workbook export

Discovery fetches the known directory URLs in `../config/discovery.yml`; it
does not require or use a Google/Bing/search-provider API key.

Example prompts:

- “Refresh the tracked event pages and export the workbook.”
- “Find new US CPG packaging trade show candidates and add them.”

The second prompt causes Claude to call `discover_conferences()`. Scheduled
refreshes never invoke this discovery tool.

MCP does not schedule the scraper. Keep the independent macOS `launchd` job for
`python3 run.py --loop --interval 900` if you want background 15-minute runs.
