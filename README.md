# Insika Conference & Speaker Scraper

Daily-runnable scraper that tracks US marketing/retail conferences and their
speaker lineups, flags changes, and exports a spreadsheet snapshot. Built to
run standalone now, and to drop into N8N or cron later without a rewrite.

## What this actually does right now (read before relying on it)

- **Event metadata tracking works today**, for all 11 conferences from the
  original research: dates, location, lineup status, source URLs.
- **Change detection logic works today**, verified with test data: new
  speakers get logged as `speaker_added`, speakers who disappear from a page
  get marked inactive and logged as `speaker_removed` (not deleted -- full
  history stays in the DB), and event metadata changes (e.g. status flipping
  from "Unconfirmed" to "Confirmed") get logged too.
- **Actual speaker scraping (the parsing logic) is NOT yet verified against
  live pages.** The selectors in `adapters/cmworld.py`, `adapters/shoptalk_fall.py`,
  and `adapters/martech_conf.py` are best-effort guesses based on what the
  research described (e.g. "Name (Company)" patterns seen in search snippets),
  not actual DOM inspection -- I don't have reliable network access to these
  specific sites from this environment to verify them. The other 8 sites are
  intentionally left as no-op stubs (status tracking only) because there
  wasn't yet a public speaker page confirmed to scrape.

**This means: run `verify_selectors.py` against each of the first 3 sites
before trusting their speaker output, and expect to fix selectors using
real browser dev tools (right-click a speaker name -> Inspect) on your own
machine.** This is genuinely a few hours of per-site work, not a bug --
every conference site has different markup, and that work can't be done
blind. The architecture is built so each fix is isolated to one file.

## Setup

```bash
pip install -r requirements.txt
playwright install chromium   # one-time, needed for JS-rendered pages
```

## Daily use

```bash
python3 run.py              # fetch, diff, update the DB, log changes
python3 export_xlsx.py      # generate a fresh spreadsheet from the DB
```

Run both daily (cron example below). The DB (`db/conferences.db`) is the
source of truth; the xlsx is a disposable view generated from it.

```cron
0 7 * * * cd /path/to/scraper && python3 run.py && python3 export_xlsx.py /path/to/Insika_Conference_Tracker.xlsx
```

## Fixing a site's selectors (the actual next step)

1. `python3 verify_selectors.py cmworld_2026`
   This saves the live page HTML to `debug_html/cmworld_2026.html` and
   prints match counts for common selector guesses.
2. Open that HTML file, search (Ctrl+F) for a speaker name you know is on
   the page (e.g. "Marc Pritchard" for CMWorld), and look at the surrounding
   tags/classes in the source.
3. Edit the `scrape()` function in the matching adapter file
   (`adapters/cmworld.py` etc.) to use the real selectors.
4. Re-run `python3 verify_selectors.py <event_id>` until match counts look
   right, then run `python3 run.py` and check `Speaker Leads` in the export.

## Adding a 12th conference later

1. Copy the pattern in `adapters/martech_conf.py` (simplest example) into a
   new file, e.g. `adapters/my_new_event.py`.
2. Define an `EventMeta` with a unique `event_id`.
3. Write `scrape(html) -> list[dict]` once you've inspected the real page.
4. Add one line to `adapters/__init__.py`'s `REGISTRY`.

Nothing in `run.py`, `db.py`, or `export_xlsx.py` needs to change.

## Database schema (db/conferences.db)

- `events` -- one row per conference, tracks metadata + when it last changed
- `speakers` -- one row per (event, speaker, session); `is_active=0` means
  no longer found on the most recent crawl, but kept for history
- `change_log` -- append-only log of every detected change, append-only by
  design so you can audit what happened and when
- `page_cache` -- content hash per URL, used to skip re-parsing unchanged
  pages (keeps daily runs fast and avoids hammering sites with no new info)

## Politeness / ToS notes

- Custom User-Agent identifies this as research traffic (edit the email in
  `fetcher.py`'s `USER_AGENT` to something real before running for real).
- 2-second minimum delay between requests to the same domain.
- Retries with backoff, but gives up after 2 retries rather than hammering
  a site that's down or blocking.
- This is built for the same kind of personal/internal research use as the
  original manual spreadsheet -- not for bypassing logins, paywalls, or
  CAPTCHAs, and not for high-volume hitting of any single site.

## Known gaps / honest limitations

- No email/phone scraping -- by design, matches the original task scope.
  Feed `Speaker Leads` company+name into Apollo/Instantly/HubSpot for that.
- No JS-bot-detection bypass (Cloudflare challenge pages, etc.) -- if a site
  blocks the headless browser, this won't fight through it.
- `MarketingProfs B2B Forum` has no verified direct source URL yet --
  the named speakers (Handley, Sutherland, Natividad) came from a secondary
  aggregator in the original research, not marketingprofs.com directly.
- `B2B Marketing Expo`, `Money20/20`, `DigiMarCon`, `Groceryshop`, and
  `Forrester EMEA` are tracked as stubs with no scraping yet -- they were
  "Unconfirmed" in the original research too, so there was nothing to
  scrape at build time.
