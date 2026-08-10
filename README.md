# U.S. Marketing Event Hunter

This project discovers and tracks upcoming U.S. marketing, retail, CPG,
commerce, and martech events. SQLite is the source of truth; the workbook and
HTML dashboard are generated views.

## Setup

```bash
git clone <repo>
cd <repo>
pip3 install -r requirements.txt
playwright install chromium
python3 run.py
python3 generate_dashboard.py
```

The last command prints the absolute path to `dashboard.html`. Open that file
in a browser. It is a self-contained, read-only snapshot that uses inline CSS
and data embedded in the file, with no background service or external asset
dependency.

The earlier EventScout visual UI is also retained as a static, API-free preview
in `index.html` and `frontend/`. It preserves the search, shortlist, calendar,
theme, and event-detail interactions. Use `dashboard.html` when you need the
current SQLite-backed event snapshot.

## Normal use

```bash
python3 run.py                 # refresh registered event pages and export
python3 generate_dashboard.py  # regenerate the read-only dashboard
python3 export_xlsx.py         # regenerate the workbook explicitly
python3 cleanup_db.py          # audit invalid rows; dry-run by default
python3 -m unittest discover -s scraper/tests -v
```

Routine refreshes do not discover new conferences. In Claude Code, use the
project MCP tool `discover_conferences()` when you want an on-demand discovery
pass. It fetches only the known directory/index URLs in
`config/discovery.yml`; it does not use Google, Bing, or another search-engine
API. Candidates with academic signals, missing dates, missing locations,
past dates, or non-U.S. locations are rejected and logged.

## Claude Code

Create the local MCP configuration from the portable example:

```bash
cp .mcp.json.example .mcp.json
claude mcp list
claude
```

Approve the project MCP server when Claude Code asks. Available operations
include database status, event/speaker/exhibitor reads, tracked-event refresh,
on-demand conference discovery, workbook export, and `open_dashboard()`.
`open_dashboard()` regenerates the HTML snapshot and opens it in the default
browser.

`refresh_event_data()` and `discover_conferences()` also regenerate both
`Event Hunter.xlsx` and `dashboard.html`. Their responses include the output
paths. The dashboard displays the actual Events Calendar, Speaker Leads, and
Exhibitor Leads counts from that same SQLite export state.

Typical Claude Code prompts:

```text
Refresh the tracked event data, export the workbook, and open the dashboard.
Discover new conferences, export the workbook, and open the dashboard.
Open the dashboard.
```

The project also includes Claude Code shortcuts: `/scan`, `/discover`, and
`/dashboard`. These map to the refresh, directory discovery, and dashboard
MCP tools so a handoff user does not need to remember the tool names.

The MCP bridge does not schedule scraping. For recurring refreshes, use an
operating-system scheduler or run `python3 run.py --loop --interval 900`.

## Portable handoff

To prepare a ZIP for another Mac, run:

```bash
python3 prepare_handoff.py
```

The ZIP includes the tracked source, the current SQLite snapshot, and the
latest workbook/dashboard. The recipient can unzip it and double-click
`setup_claude.command`, followed by `start_claude.command`, to use the agent
from Claude Code without manually installing the project dependencies or
changing directories. See [HANDOFF_FOR_SIARA.md](HANDOFF_FOR_SIARA.md) for
the handoff instructions and the limitation that Claude's hosted website
cannot directly execute a local MCP server.

## Getting updates

```bash
git pull
pip3 install -r requirements.txt
playwright install chromium
python3 run.py
python3 generate_dashboard.py
```

Git synchronizes code and configuration, not the local SQLite database or
generated workbook. Each machine creates its own database with `db.init_db()`
when `run.py` or `generate_dashboard.py` starts.

## Project layout

- `adapters/` — event, speaker, exhibitor, and directory parsers
- `config/discovery.yml` — editable directory/index source list
- `db.py` — SQLite schema and reconciliation
- `run.py` — scraper orchestration
- `generate_dashboard.py` — self-contained read-only dashboard generator
- `export_xlsx.py` — workbook generation
- `cleanup_db.py` — dry-run-first cleanup for invalid event rows
- `scraper/mcp_server.py` — Claude Code MCP bridge
- `scraper/tests/` — parser, database, export, and runner tests

The project does not bypass logins, CAPTCHAs, paywalls, bot protection, or
site terms of service. It does not scrape email addresses or phone numbers.
