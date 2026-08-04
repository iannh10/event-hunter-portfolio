"""
Stub adapters for events where, as of this build, no public speaker list
existed yet (status: Unconfirmed/Partial) or the site wasn't deeply
inspected for DOM structure. These still track event metadata and will
get checked on each run (so lineup_status changes get logged even before
speaker scraping is built), but the generic scrape() intentionally returns
[] rather than guessing at selectors with zero research backing. Unbound is
the exception: its public card markup has been inspected and uses the
dedicated scrape_unbound() parser below.

When a site moves from Unconfirmed -> Confirmed (i.e. it actually
publishes a speaker page), build out a real scrape() following the
pattern in cmworld.py / martech_conf.py, and remove it from this file.
"""
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from .base import EventMeta, empty_speaker

UNBOUND_2026 = EventMeta(
    event_id="unbound_2026",
    name="UNBOUND 2026 (formerly INBOUND)",
    dates="Sep 16-18, 2026",
    location="Boston, MA",
    focus_area="Marketing, sales, RevOps, CX",
    est_attendees="13,000+",
    lineup_status="Partial lineup",
    speaker_source_url="https://unbound.hubspot.com/speakers",
    event_url="https://unbound.hubspot.com/",
    notes="Marquee keynotes public (Tom Brady, Cynthia Erivo, Mel Robbins); full breakout/practitioner list pending.",
    render=True,
    region="US",
)

# GROCERYSHOP_2026 — graduated to adapters/groceryshop.py (real scraper built)

B2B_EXPO_FALL_2026 = EventMeta(
    event_id="b2b_expo_fall_2026",
    name="B2B Marketing Expo US Fall 2026",
    dates="Sep 23, 2026",
    location="Las Vegas, NV",
    focus_area="Demand gen, B2B martech, agencies",
    est_attendees="TBD",
    lineup_status="Unconfirmed",
    speaker_source_url="",
    event_url="https://vendelux.com/blog/martech-conferences",
    notes="Speaker list not yet surfaced; direct site not yet identified/verified.",
    render=False,
)

FORRESTER_EMEA_2026 = EventMeta(
    event_id="forrester_b2b_emea_2026",
    name="Forrester B2B Summit EMEA 2026",
    dates="Sep 28-29, 2026",
    location="London, UK",
    focus_area="B2B GTM, revenue alignment",
    est_attendees="1,500+",
    lineup_status="Unconfirmed",
    speaker_source_url="",
    event_url="https://www.forrester.com/events/marketing/",
    notes="NOT US-based -- included for completeness only.",
    render=False,
    region="EMEA",
)

MARKETINGPROFS_B2B_FORUM_2026 = EventMeta(
    event_id="marketingprofs_b2b_forum_2026",
    name="MarketingProfs B2B Forum 2026",
    dates="Nov 2-4, 2026",
    location="Boston, MA",
    focus_area="B2B marketing, content, brand",
    est_attendees="TBD",
    lineup_status="Partial lineup",
    speaker_source_url="",
    event_url="https://events.marketingprofs.com/b2b-forum/",
    notes="Named speakers (Ann Handley, Rory Sutherland, Amanda Natividad) sourced from a secondary aggregator, not yet verified directly on marketingprofs.com. Verify official URL before building scrape().",
    render=False,
)

# MONEY2020_USA_2026 — graduated to adapters/money2020.py (real scraper built)

DIGIMARCON_US_2026 = EventMeta(
    event_id="digimarcon_us_2026",
    name="DigiMarCon (various US editions)",
    dates="Multiple dates, various US cities",
    location="Multiple US cities",
    focus_area="Digital marketing, broad",
    est_attendees="Varies by city",
    lineup_status="Unconfirmed",
    speaker_source_url="",
    event_url="https://digimarcon.com/",
    notes="Runs many regional US editions across the year -- treat as a recurring source, not a single event. Needs its own per-city tracking if pursued further.",
    render=False,
)

EVENTS = [
    UNBOUND_2026,
    # GROCERYSHOP_2026 — see adapters/groceryshop.py
    B2B_EXPO_FALL_2026,
    FORRESTER_EMEA_2026,
    MARKETINGPROFS_B2B_FORUM_2026,
    # MONEY2020_USA_2026 — see adapters/money2020.py
    DIGIMARCON_US_2026,
]


def scrape(html: str) -> list[dict]:
    # Intentionally a no-op: no verified speaker page structure yet.
    # See module docstring.
    return []


def scrape_unbound(html: str) -> list[dict]:
    """Parse the public Unbound speaker cards.

    The page currently renders cards as ``div.speakers-grid-card``.  The
    metadata paragraph uses ``Title @ Company`` when a company is present;
    title-only cards are retained with a blank company rather than guessing.
    """
    soup = BeautifulSoup(html, "html.parser")
    speakers = []
    seen = set()

    cards = soup.select("div.speakers-grid-card, [class*='speakers-grid-card']")
    for card in cards:
        name_link = card.select_one("a.speaker-name, a[class*='speaker-name']")
        if not name_link:
            continue
        name = " ".join(name_link.get_text(" ", strip=True).split())
        if not name:
            continue

        metadata = card.select_one("p")
        raw_metadata = metadata.get_text(" ", strip=True) if metadata else ""
        title, company = raw_metadata, None
        if " @ " in raw_metadata:
            title, company = raw_metadata.split(" @ ", 1)

        profile_url = name_link.get("href")
        if profile_url:
            profile_url = urljoin(UNBOUND_2026.event_url, profile_url)

        key = (name.casefold(), profile_url or "")
        if key in seen:
            continue
        seen.add(key)

        speaker = empty_speaker(name)
        speaker.update({
            "title": title.strip() or None,
            "company": company.strip() if company else None,
            "profile_url": profile_url,
        })
        speakers.append(speaker)

    return speakers
