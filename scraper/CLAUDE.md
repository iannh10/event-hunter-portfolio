# U.S. Marketing Event Hunter

This project discovers and tracks upcoming U.S. marketing conferences,
speakers, and exhibitors.

## Operating rules

- SQLite at `db/conferences.db` is the source of truth.
- Use official event pages as primary sources.
- Discovery uses only the configured directory/index URLs; there is no search
  engine API dependency.
- Do not bypass logins, CAPTCHAs, paywalls, bot protection, or site terms.
- Keep event, speaker, and exhibitor records separate.
- Preserve missing records as inactive history; do not delete them casually.
- Validate parsed records and sample fields, not only selector counts.

## Useful commands

```bash
python3 run.py                 # one speaker + exhibitor scrape, then export
python3 generate_dashboard.py  # write the read-only HTML snapshot
python3 export_xlsx.py
python3 -m unittest discover -s tests -v
```

The MCP bridge is `mcp_server.py`. It exposes read operations plus asynchronous
tracked-event and directory-backed scans, workbook export, and
`get_dashboard_url()`. Local Claude Code uses stdio; the same module exposes
authenticated Streamable HTTP for a remote deployment.
