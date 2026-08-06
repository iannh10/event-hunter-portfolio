# Event Hunter

Portable event dashboard and scraper. The frontend, API, MCP bridge, scraper
adapters, SQLite data layer, and Render configuration live in this project.

## Project layout

```text
frontend/                           dashboard UI for Vercel
api_server.py                       dashboard + scraper API
remote_mcp_server.py                Streamable HTTP MCP bridge
scraper/                            bundled scraper and SQLite data layer
adapters/, run.py, db.py            original scraper compatibility files
render.yaml                         Render web-service configuration
```

The original scraper remains available at the repository root for existing
cron, Claude Code, and N8N workflows. The dashboard uses the frontend in
`frontend/` and the portable scraper copy in `scraper/` by default. The
scraper can be pointed at another checkout with
`EVENT_HUNTER_SCRAPER_ROOT`.

## Run locally

```bash
python3 -m pip install -r requirements.txt
playwright install chromium
python3 api_server.py
```

Open <http://127.0.0.1:4174>. The API is available at `/api/health`,
`/api/events`, and `/api/scrape`.

To run a scrape directly:

```bash
python3 scraper/run.py --with-aggregators
python3 scraper/export_xlsx.py "Event Hunter.xlsx"
```

The optional discovery pass uses Bing Web Search or Google Custom Search; it
no longer reads the hard-coded Wikipedia conference list. Configure one
provider before running it:

```bash
# Bing (preferred when both are configured)
export BING_SEARCH_API_KEY="..."
export EVENT_SEARCH_PROVIDER=bing

# Or Google Custom Search JSON API
export GOOGLE_SEARCH_API_KEY="..."
export GOOGLE_CSE_ID="..."
export EVENT_SEARCH_PROVIDER=google
```

Discovery adds negative Autodesk terms to each query and rejects any result or
verified event page containing Autodesk or Autodesk-product references. Search
results are still candidates with TBD metadata; they must be reviewed and
given an official speaker or exhibitor source before they become fully tracked.
Page verification can be disabled for local parser tests with
`EVENT_SEARCH_VERIFY_PAGES=0`, but it is enabled by default.

The original root-level commands remain supported:

```bash
python3 run.py
python3 export_xlsx.py
```

To run the remote MCP bridge locally:

```bash
MCP_PORT=8787 python3 remote_mcp_server.py
```

The bridge is intentionally local-only by default. A public deployment needs
HTTPS and authentication before it is connected to Claude web.

## Deploy on Render

Create a Render **Web Service** from this repository. `render.yaml` supplies
the build command, start command, `/api/health` check, persistent database
disk, and a 15-minute Cron Job. Render provides the `PORT` environment
variable; `api_server.py` binds to it automatically.

The Cron Job runs on `*/15 * * * *` in UTC. It calls the web service's
authenticated `/api/scheduled-scrape` endpoint, so the scraper and dashboard
use the same SQLite database. The schedule intentionally excludes the optional broad
discovery pass; enable that separately only after a supported search provider
is configured.

The web service needs a paid instance because its persistent disk is required,
and Render Cron Jobs have a minimum monthly charge. Render Cron Jobs cannot
access a persistent disk directly, which is why this project uses the small
`scheduled_scrape.py` HTTP trigger.

Render's Blueprint creates `EVENT_HUNTER_SCHEDULE_TOKEN` automatically. Do not
replace it with a value committed to `render.yaml`.

## Deploy the dashboard on Vercel

Import this GitHub repository into Vercel and set **Root Directory** to
`frontend`. Leave the framework, build command, and output directory at their
static-site defaults. This keeps Vercel focused on the HTML/CSS/JavaScript
dashboard; the Python API and scraper belong on Render.

## Scraper notes

The database is the source of truth and the workbook is a generated snapshot.
The scraper tracks event metadata, speaker changes, exhibitors, and fetch
errors. It uses polite delays and does not bypass logins, paywalls, CAPTCHAs,
or bot protection. Detailed scraper notes and selector guidance remain in
`scraper/README.md`.
