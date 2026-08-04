"""
The MarTech Conference -- martech.org/conference/

Research showed this site posts full speaker bios on static-looking pages
(e.g. martech.org/conference/may/agenda/) with name, title/role, and a bio
paragraph per speaker -- no calendar widget, likely server-rendered.
This is the LOWEST-RISK adapter to get working since it's probably plain
HTML. Selectors are still placeholders pending live DOM inspection, but
render=False is a reasonable starting guess (try static first; flip to
True if scrape() returns nothing).
"""
from bs4 import BeautifulSoup
from .base import EventMeta, empty_speaker

EVENT_SEPT = EventMeta(
    event_id="martech_conf_sept_2026",
    name="The MarTech Conference (Sept)",
    dates="Sep 2, 2026",
    location="Virtual (US-hosted)",
    focus_area="Martech, analytics, attribution",
    est_attendees="Thousands (virtual)",
    lineup_status="Confirmed lineup",
    speaker_source_url="https://martech.org/conference/september/speakers/",
    event_url="https://martech.org/conference/",
    notes="Free virtual event; speaker bios historically posted as plain HTML.",
    render=False,
)

EVENT_NOV = EventMeta(
    event_id="martech_conf_nov_2026",
    name="The MarTech Conference (Nov)",
    dates="Nov 4, 2026",
    location="Virtual (US-hosted)",
    focus_area="Martech, analytics, CX",
    est_attendees="Thousands (virtual)",
    lineup_status="Unconfirmed",
    speaker_source_url="https://martech.org/conference/november/speakers/",
    event_url="https://martech.org/conference/november/",
    notes="Same organizer/format as Sept edition; speakers typically post closer to date.",
    render=False,
)

# Two events, one parser -- registry will call scrape() once per event_id.
EVENTS = [EVENT_SEPT, EVENT_NOV]


def scrape(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    speakers = []

    # Select speaker box elements
    speaker_cards = soup.select(".spkrbox")

    for card in speaker_cards:
        a_el = card.select_one("a")
        if not a_el:
            continue
        name = a_el.get_text(strip=True)
        if not name:
            continue

        em_el = card.find("em")
        title = em_el.get_text(strip=True) if em_el else None

        company = None
        if em_el:
            sibling = em_el.next_sibling
            if sibling:
                company = str(sibling).strip().lstrip(",").strip()

        sp = empty_speaker(name)
        sp["title"] = title
        sp["company"] = company
        speakers.append(sp)

    return speakers

