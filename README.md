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
the build command, start command, and `/api/health` check. Render provides the
`PORT` environment variable; `api_server.py` binds to it automatically.

The free Render filesystem is ephemeral. For production use, move the SQLite
database to persistent storage or a hosted database so a restart does not
discard newly scraped records.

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
