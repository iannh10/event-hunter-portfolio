# U.S. Marketing Event Hunter

This project discovers and tracks U.S. marketing conferences, speakers, and
exhibitors.

## Operating rules

- SQLite at `db/conferences.db` is the source of truth.
- Use official event pages as primary sources.
- Treat search results and aggregators as candidate discovery, not final proof.
- Do not bypass logins, CAPTCHAs, paywalls, bot protection, or site terms.
- Keep event, speaker, and exhibitor records separate.
- Preserve missing records as inactive history; do not delete them casually.
- Validate parsed records and sample fields, not only selector counts.

## Useful commands

```bash
python3 run.py                 # one speaker + exhibitor scrape, then export
python3 export_xlsx.py
python3 -m unittest discover -s tests -v
```

The MCP bridge is `mcp_server.py`. It exposes read operations plus tracked-event
refresh, on-demand directory-backed `discover_conferences()`, and workbook-export
tools to Claude Code. Discovery fetches only configured URLs and never runs as
part of a routine refresh.
