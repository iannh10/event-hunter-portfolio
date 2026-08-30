"""
Cosmopack North America (co-located with Cosmoprof NA) -- Las Vegas

Cosmopack is the only Americas event fully dedicated to the beauty supply
chain: raw materials & ingredients, private label & contract manufacturing,
primary & secondary packaging, and machinery.

WHY THIS IS IN THE TRACKER
────────────────────────────
Per team guidance (Jul 2026), traditional marketing conferences are
over-saturated with vendors. Cosmopack is a *supply-chain* trade show
where the attendees are cosmetics and CPG *brands* (buyers) — not
marketers. The signal-to-noise ratio for lead generation is expected
to be meaningfully higher.

Target attendee personas:
  • R&D / Product Development directors at beauty & CPG brands
  • Packaging buyers / procurement leads
  • Brand founders sourcing contract manufacturers
  • Private-label managers at salon or DTC brands

SCRAPING NOTES
──────────────
Cosmopack does not publish a named speaker list (it is a trade show, not
a conference). The primary data source is the exhibitor directory on the
Cosmoprof NA platform — typically behind a JS-rendered search UI.

The company parser lives in adapters/exhibitors.py and is registered as an
exhibitor source. The legacy scrape() function remains unused by the speaker
registry because this event has no speaker list.

Two editions exist:
  • Las Vegas  — July 13-15, 2026  (Mandalay Bay Convention Center)
  • Miami      — January 26-28, 2027 (Miami Beach Convention Center)
"""
from .base import EventMeta

EVENT_LV = EventMeta(
    event_id="cosmopack_na_lv_2026",
    name="Cosmopack North America — Las Vegas 2026",
    dates="Jul 13-15, 2026",
    location="Las Vegas, NV (Mandalay Bay Convention Center)",
    focus_area="CPG / Beauty supply chain: packaging, contract manufacturing, raw materials, ingredients",
    est_attendees="30,000+ (Cosmoprof NA combined)",
    lineup_status="Unconfirmed",   # trade show — no speaker list; exhibitor directory is the data source
    speaker_source_url="",
    directory_type="exhibitors",
    directory_source_url="https://lasvegas-directory.cosmoprofnorthamerica.com/marketplace/exhibitors?resetFilters=true",
    event_url="https://cosmoprofnorthamerica.com/cosmopack/",
    notes=(
        "Supply-chain trade show, not a marketing conference. Attendees are beauty/CPG brand "
        "buyers (R&D, packaging procurement, private-label managers), not marketers. "
        "Lower vendor saturation = higher lead quality per team recommendation Jul 2026. "
        "Exhibitor directory is JS-rendered; the parser captures public directory cards. "
        "Miami edition tracked separately as cosmopack_na_miami_2027."
    ),
    render=True,   # exhibitor search is JS-rendered
)

EVENT_MIAMI = EventMeta(
    event_id="cosmopack_na_miami_2027",
    name="Cosmopack North America — Miami 2027",
    dates="Jan 26-28, 2027",
    location="Miami Beach, FL (Miami Beach Convention Center)",
    focus_area="CPG / Beauty supply chain: packaging, contract manufacturing, raw materials, ingredients",
    est_attendees="TBD",
    lineup_status="Unconfirmed",
    speaker_source_url="",
    directory_type="exhibitors",
    directory_source_url="",
    event_url="https://cosmoprofnorthamerica.com/miami/",
    notes=(
        "Miami edition of Cosmopack NA. Same supply-chain focus as the LV show. "
        "Exhibitor list not yet published. Track once the LV 2026 exhibitor scraper "
        "is validated — reuse the same adapter."
    ),
    render=True,
)


def scrape(html: str) -> list[dict]:
    """
    Intentional no-op stub.

    Cosmopack is a trade show with an exhibitor directory, not a speaker-list
    conference. The exhibitor search UI is JS-rendered and has not yet been
    inspected for DOM selectors.

    TODO: once the exhibitor directory is live and verified, implement a real
    scraper here that returns dicts keyed as:
      { "name": <company name>, "title": None, "company": <company name>,
        "session_topic": <product category>, "profile_url": <exhibitor page> }
    and switch both EVENTs to lineup_status="Confirmed lineup".
    """
    return []
