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
- one-shot scraper refreshes
- opt-in aggregator discovery
- workbook export

Before asking Claude Code to run discovery, configure `BING_SEARCH_API_KEY`
or `GOOGLE_SEARCH_API_KEY` plus `GOOGLE_CSE_ID`. Discovery uses search results
only as candidates and applies the strict Autodesk exclusion/page-verification
filter before writing event stubs.

MCP does not schedule the scraper. Keep the independent macOS `launchd` job for
`python3 run.py --loop --interval 900` if you want background 15-minute runs.
