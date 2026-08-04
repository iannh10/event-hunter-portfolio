# Event Hunter

Portable event dashboard and scraper. The frontend, API, MCP bridge, scraper
adapters, SQLite data layer, and deployment configuration live in this one
project.

## Project layout

```text
index.html / styles.css / app.js   dashboard UI
api_server.py                       dashboard + scraper API
remote_mcp_server.py                Streamable HTTP MCP bridge
scraper/                            bundled scraper and SQLite data layer
render.yaml                         Render web-service configuration
```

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
