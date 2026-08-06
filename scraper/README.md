# U.S. Marketing Event Hunter

Daily-runnable event intelligence agent for discovering and tracking U.S.
marketing conferences, trade shows, speakers, and exhibitors. The project is
designed for broad marketing research: B2B, demand generation, martech,
content, brand, ecommerce, retail media, customer experience, advertising, and
related CPG and commerce events.

## What it does

- Tracks event dates, locations, regions, focus areas, lineup status, and source URLs.
- Scrapes public speaker pages with site-specific adapters.
- Scrapes public exhibitor directories into a separate company-lead pipeline.
- Detects additions, removals, metadata changes, and fetch/parse failures.
- Preserves disappeared records as inactive history rather than deleting them.
- Exports a workbook with Events Calendar, Speaker Leads, Exhibitor Leads, and Change Log sheets.
- Filters past events and sorts upcoming events chronologically.

The current registry is a curated starter set, not a claim that it contains
every U.S. marketing conference. Add event adapters as research expands.

## Setup

```bash
pip install -r requirements.txt
playwright install chromium   # needed for JavaScript-rendered pages
```

## Daily use

```bash
python3 run.py
python3 export_xlsx.py
python3 cleanup_db.py
python3 -m unittest discover -s tests -v
```

Run search-based aggregator discovery explicitly when researching new events.
It uses Bing Web Search or Google Custom Search and requires one provider's
credentials:

```bash
# Bing
export BING_SEARCH_API_KEY="..."
export EVENT_SEARCH_PROVIDER=bing

# Or Google Custom Search JSON API
export GOOGLE_SEARCH_API_KEY="..."
export GOOGLE_CSE_ID="..."
export EVENT_SEARCH_PROVIDER=google

python3 run.py --with-aggregators
```

The discovery adapter adds negative Autodesk terms to each query and rejects
results whose metadata or verified event page mentions Autodesk or Autodesk
products. It is intentionally conservative and stores only unconfirmed event
stubs with TBD dates/location until an official source is reviewed. Set
`EVENT_SEARCH_VERIFY_PAGES=0` only for offline parser tests.

For recurring monitoring:

```bash
python3 run.py --loop --interval 3600
```

## Claude Code integration

The project includes a local MCP bridge in `mcp_server.py` and a project-scoped
`.mcp.json`. Install the requirements, then open the project with Claude Code:

```bash
python3 -m pip install -r requirements.txt
claude mcp list
claude
```

If Python is installed at a different path, update the `command` value in
`.mcp.json`. Claude Code will ask you to approve the project MCP server before
using it. The bridge exposes database status, events, discovery candidates,
speakers, exhibitors, recent changes, one-shot refreshes, aggregator discovery,
and workbook export.

MCP does not replace scheduling. For Render, the root `render.yaml` provisions
a 15-minute Cron Job that calls the authenticated dashboard API, keeping the
web service and scraper on the same persistent SQLite database. Locally, use
macOS `launchd` or another scheduler to run `python3 run.py --loop --interval
900` independently.

The database at `db/conferences.db` is the source of truth. The generated
workbook is a disposable review and outreach view.

## Project layout

- `adapters/` — event, speaker, exhibitor, and discovery parsers
- `.agents/skills/us-marketing-event-hunt/SKILL.md` — operating instructions for the agent
- `db.py` — SQLite schema, normalization, and reconciliation
- `run.py` — speaker and exhibitor orchestration
- `verify_selectors.py` — live or fixture parser verification
- `export_xlsx.py` — workbook generation
- `cleanup_db.py` — dry-run cleanup of known out-of-scope records
- `tests/` — parser, database, export, and runner tests

## Adding an event

1. Confirm the official event URL, dates, location, marketing category, and region.
2. Find the official speaker or exhibitor source.
3. Determine whether the page requires JavaScript rendering.
4. Inspect the actual DOM and save a fixture when possible.
5. Add an `EventMeta` and parser in `adapters/<event_slug>.py`.
6. Register speaker sources in `REGISTRY` or company directories in `EXHIBITOR_REGISTRY`.
7. Verify parsed records, not merely CSS selector counts:

   ```bash
   python3 verify_selectors.py <event_id> --html debug_html/<event_id>.html
   ```

8. Add focused tests and run the full suite before trusting the live output.

## Data model

- `events` — event metadata, region, source type, and change timestamps
- `speakers` — active and historical public speaker records
- `exhibitors` — active and historical public company records
- `change_log` — append-only audit trail
- `page_cache` — content hashes used to avoid unnecessary parsing

Speaker and exhibitor data are intentionally separate. A company directory
must not be converted into invented people or speaker leads.

## Data quality and source boundaries

The scraper normalizes whitespace, skips nameless records, deduplicates repeated
markup, and preserves known fields when a later page omits them. Empty parser
results do not update the content hash, so a selector failure is retried.

Use official event pages as the primary source. Search snippets, secondary
calendars, and unsourced speaker names are discovery leads only. The project
does not bypass logins, CAPTCHAs, paywalls, bot detection, or site terms of
service. It does not scrape email addresses or phone numbers.

The optional cleanup command is dry-run by default:

```bash
python3 cleanup_db.py
python3 cleanup_db.py --apply
```

Back up the database before applying changes.

## Branding and scope

This project is intentionally independent from any company-specific event
program. It is a general U.S. marketing-conference tracker and can be adapted
to a particular team by adding categories, scoring fields, or approved event
sources without changing the core fetch and reconciliation pipeline.
