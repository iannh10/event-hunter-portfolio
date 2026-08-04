"""
Groceryshop 2026 -- groceryshop.com/speakers

Server-rendered speaker grid with clean, well-structured HTML.
Each speaker lives in a `.speaker-box` div containing:
  - `.speaker-name`      → full name
  - `.speaker-jobtitle`  → role/title
  - `.speaker-company`   → company name

Static fetch (render=False) works — no JS needed for the speaker list.
"""
from bs4 import BeautifulSoup
from .base import EventMeta, empty_speaker

EVENT = EventMeta(
    event_id="groceryshop_2026",
    name="Groceryshop 2026",
    dates="Sep 22-24, 2026",
    location="Las Vegas, NV (Mandalay Bay)",
    focus_area="Grocery, CPG, retail media",
    est_attendees="5,000+",
    lineup_status="Confirmed lineup",
    speaker_source_url="https://groceryshop.com/speakers",
    event_url="https://groceryshop.com/home",
    notes="Part of Shoptalk Innovation Week. 150+ speakers from grocery, mass, club, drug, dollar, c-store, pharmacy, and CPG.",
    render=False,  # Server-rendered HTML — no JS needed
)


def scrape(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    speakers = []
    seen = set()  # deduplicate by lowercase name

    for box in soup.select(".speaker-box"):
        name_el = box.select_one(".speaker-name")
        if not name_el:
            continue
        name = name_el.get_text(strip=True)
        if not name:
            continue

        # Deduplicate — the page may include modal duplicates
        name_lower = name.lower()
        if name_lower in seen:
            continue
        seen.add(name_lower)

        title_el = box.select_one(".speaker-jobtitle")
        title = title_el.get_text(strip=True) if title_el else None

        company_el = box.select_one(".speaker-company")
        company = company_el.get_text(strip=True) if company_el else None

        sp = empty_speaker(name)
        sp["title"] = title
        sp["company"] = company
        speakers.append(sp)

    return speakers
