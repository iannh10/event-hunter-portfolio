"""
Content Marketing World 2026 -- schedule.contentmarketingworld.com

NOTE: This page renders its session/speaker grid via JS (confirmed during
research -- the schedule tool shows "Loading..." and "Load More Sessions").
render=True is required. The actual CSS selectors below are BEST-GUESS
based on common scheduling-platform patterns (this site appears to run on
a conference-scheduling SaaS, likely Cvent or similar) and MUST be verified
against the live DOM before this adapter is trusted. See verify_selectors.py.
"""
from bs4 import BeautifulSoup
from .base import EventMeta, empty_speaker

EVENT = EventMeta(
    event_id="cmworld_2026",
    name="Content Marketing World 2026",
    dates="Oct 5-7, 2026",
    location="Denver, CO",
    focus_area="Content strategy, SEO, AI content",
    est_attendees="3,400+",
    lineup_status="Confirmed lineup",
    speaker_source_url="https://schedule.contentmarketingworld.com/",
    event_url="https://www.contentmarketingworld.com/",
    notes="Speaker selection closed; sessions post on a rolling basis ('new sessions added weekly').",
    render=True,
    wait_selector="main h2, [role='tablist'], a[href^='/session/']",
)


def scrape(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    speakers = []

    session_cards = soup.select(".sb5-session-detail")

    for card in session_cards:
        title_el = card.select_one(".sb5-session-title a")
        if not title_el:
            continue
        session_topic = title_el.get_text(strip=True)

        speakers_container = card.select_one(".sb5-speakers")
        if not speakers_container:
            continue

        speaker_links = speakers_container.select("a.speaker_link")
        for link in speaker_links:
            name = link.get_text(strip=True)
            if not name:
                continue

            profile_url = link.get("href")
            if profile_url and profile_url.startswith("/"):
                profile_url = f"https://schedule.contentmarketingworld.com{profile_url}"

            company = None
            company_el = link.find_next_sibling(class_="speaker_company")
            if company_el:
                company_text = company_el.get_text(strip=True)
                if company_text.startswith("(") and company_text.endswith(")"):
                    company = company_text[1:-1].strip()
                else:
                    company = company_text

            sp = empty_speaker(name)
            sp["company"] = company
            sp["session_topic"] = session_topic
            sp["profile_url"] = profile_url
            speakers.append(sp)

    return speakers

