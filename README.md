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

The earlier Event Hunter visual UI is also retained as a static, API-free preview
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

Routine refreshes do not discover new conferences. In Claude Code or through
the remote MCP connector, use `start_scan(with_aggregators=true)` for an
on-demand discovery pass, then poll `get_scan_status(job_id)` until it is
complete or failed. It fetches only the known directory/index URLs in
`config/discovery.yml`; it does not use Google, Bing, or another search-engine
API. Candidates with academic signals, missing dates, missing locations,
past dates, or non-U.S. locations are rejected and logged.

## Claude Code

Create the local stdio MCP configuration from the portable example:

```bash
cp .mcp.json.example .mcp.json
claude mcp list
claude
```

Approve the project MCP server when Claude Code asks. Available operations
include database status, event/speaker/exhibitor reads, targeting-profile
management, asynchronous scans, workbook export, and `get_dashboard_url()`.
A scan returns immediately with a persistent `job_id`; poll
`get_scan_status(job_id)` before reporting its result. Pass
`profile_id` to `start_scan` to refresh and count only that profile's matched
events. Completed scans regenerate both `Event Hunter.xlsx` and
`dashboard.html`. The dashboard displays the actual Events Calendar, Speaker
Leads, and Exhibitor Leads counts from that same SQLite export state.

Typical Claude Code prompts:

```text
Start a scan of tracked event data, wait for it to complete, export the workbook, and return the dashboard URL.
Start a discovery scan for new U.S. marketing, retail, and CPG conferences, wait for it to complete, and return the dashboard URL.
Return the dashboard URL.
```

The project also includes Claude Code shortcuts: `/scan`, `/discover`, and
`/dashboard`. These map to the refresh, directory discovery, and dashboard
MCP tools so a handoff user does not need to remember the tool names.

The local stdio MCP bridge does not schedule scraping. The repository includes
`.github/workflows/scan.yml`, which calls the deployed HTTP service weekly on
Mondays at 08:00 UTC and also exposes a **Run workflow** button for manual scans. Add these
repository secrets before enabling it:

```text
EVENT_HUNTER_MCP_URL=https://<your-render-service>.onrender.com
EVENT_HUNTER_MCP_TOKEN=<the same MCP_TOKEN configured in Render>
```

Scheduled workflows run from GitHub's default branch, so merge this workflow
into that branch. The dashboard's manual-scan link opens this workflow page.

## Remote MCP deployment

The same server supports both transports:

```bash
MCP_TRANSPORT=stdio python3 scraper/mcp_server.py  # local Claude Code
MCP_TRANSPORT=http MCP_TOKEN=replace-me PORT=8000 python3 scraper/mcp_server.py
```

The HTTP transport exposes the Streamable HTTP endpoint at `/mcp`. It accepts
the static `Authorization: Bearer <MCP_TOKEN>` path for Claude Code and also
implements MCP-compatible OAuth (Dynamic Client Registration, S256 PKCE,
authorization-code exchange, and refresh tokens) for claude.ai custom
connectors. The generated read-only dashboard is served publicly at
`/dashboard.html`; `get_dashboard_url()` returns the value of `DASHBOARD_URL`,
normally the Render URL ending in `/dashboard.html`.

The hosted dashboard's **Download Excel** button generates the current workbook on
demand and downloads it as `Event_Hunter.xlsx`. The browser prompts for Basic Auth credentials;
by default these are the same values as `MCP_OAUTH_USERNAME` and
`MCP_OAUTH_PASSWORD`. To use separate download credentials, set
`MCP_DOWNLOAD_USERNAME` and `MCP_DOWNLOAD_PASSWORD` in Render. The route fails
closed if credentials are not configured.

Render deployment is described in `render.yaml` and uses the `Dockerfile` so
Playwright's Chromium system dependencies are installed reliably. Set these
values in Render, and never commit the passwords or tokens:

```text
MCP_TOKEN=<long random token for Claude Code>
MCP_PUBLIC_URL=https://event-hunter-remote-mcp.onrender.com
MCP_OAUTH_USERNAME=<your sign-in username>
MCP_OAUTH_PASSWORD=<strong sign-in password>
DASHBOARD_URL=https://event-hunter-remote-mcp.onrender.com/dashboard.html
```

`MCP_PUBLIC_URL` must be the service origin without `/mcp`. The OAuth username
and password are the credentials shown in the Event Hunter sign-in page when
Claude connects. OAuth clients, authorization codes, access tokens, and
refresh tokens are stored in SQLite on the persistent disk. The persistent
disk is mounted at `/data`, with `DB_PATH=/data/conferences.db`.

Render's free tier spins down when idle. That adds cold-start latency and can
kill an in-flight background scan, so reliable operation requires a paid
always-on instance. The dashboard is generated on the Render disk after each
scan and served by the same service; a separate Vercel publish/sync step is
not required when `DASHBOARD_URL` points to Render.

For claude.ai, add `https://event-hunter-remote-mcp.onrender.com/mcp` under
Customize > Connectors > Add custom connector. Claude discovers the OAuth
endpoints from the MCP protected-resource metadata, registers its client,
opens the Event Hunter sign-in page, and returns to Claude's callback URL.
After deployment, remove and re-add an earlier failed connector so Claude
does not reuse cached discovery metadata.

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
- `scraper/mcp_server.py` — dual-transport local/remote MCP bridge
- `scraper/tests/` — parser, database, export, and runner tests

The project does not bypass logins, CAPTCHAs, paywalls, bot protection, or
site terms of service. It does not scrape email addresses or phone numbers.
