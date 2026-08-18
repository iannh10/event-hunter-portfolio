# Scraper notes

The repository-root commands are the supported entrypoints:

```bash
python3 run.py
python3 generate_dashboard.py
python3 export_xlsx.py
python3 cleanup_db.py
python3 -m unittest discover -s scraper/tests -v
```

The scraper tracks event metadata, public speaker pages, public exhibitor
directories, and an append-only change log. It uses official event pages as
the primary source and preserves disappeared records as inactive history.

Discovery is an explicit, on-demand operation through the Claude Code or
remote MCP tool `start_scan(with_aggregators=true)`. Poll
`get_scan_status(job_id)` for the terminal result. It fetches the directory
URLs in `config/discovery.yml` and never calls a search-engine API. The
aggregator rejects academic conference patterns before relevance scoring, and
rejects records without a real upcoming date, a determinable U.S. location, or
a configured focus area.

`generate_dashboard.py` reads SQLite and writes one self-contained
`dashboard.html` file. It does not fetch data, start a local service, or load
external assets. The dashboard is read-only and intentionally omits fit scores.

`cleanup_db.py` is dry-run by default. Review its output, create a backup, and
use `--apply --backup PATH` only when the proposed deletions are correct.

The project does not bypass logins, CAPTCHAs, paywalls, bot protection, or site
terms of service, and it does not scrape personal contact details.
