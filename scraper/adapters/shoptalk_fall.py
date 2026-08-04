"""
Shoptalk Fall 2026 -- fall.shoptalk.com/agendas/2026-agenda

NOTE: Research showed this agenda page lists sessions with "Add to calendar"
buttons and session titles, with speaker/company names appearing inline
near each session (e.g. "...Tractor Supply's Vision for the Future of Retail").
This is also very likely JS-rendered (calendar widgets typically are).
Selectors below are UNVERIFIED placeholders -- see verify_selectors.py.
"""
from bs4 import BeautifulSoup
from .base import EventMeta, empty_speaker

EVENT = EventMeta(
    event_id="shoptalk_fall_2026",
    name="Shoptalk Fall 2026",
    dates="Sep 29-Oct 1, 2026",
    location="Nashville, TN",
    focus_area="Retail, ecommerce, retail media",
    est_attendees="3,500+",
    lineup_status="Confirmed lineup",
    speaker_source_url="https://fall.shoptalk.com/agendas/2026-agenda",
    event_url="https://fall.shoptalk.com/home",
    notes="150+ senior speakers expected; agenda already live with named sessions.",
    render=True,
    wait_selector="[class*='agenda'], [class*='session']",
)


def scrape(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    speakers = []

    session_blocks = soup.select(".agenda-session-box")

    for block in session_blocks:
        title_el = block.select_one(".alt-agenda-title h5")
        if not title_el:
            title_el = block.select_one(".alt-agenda-title")
        if not title_el:
            continue
        session_topic = title_el.get_text(strip=True)

        sp_containers = block.select(".alt-agenda-speaker-container")
        for container in sp_containers:
            name_el = container.select_one(".alt-agenda-speaker-name")
            if not name_el:
                continue
            name = name_el.get_text(strip=True)
            if not name:
                continue

            job_el = container.select_one(".alt-agenda-speaker-job")
            title = job_el.get_text(strip=True) if job_el else None

            company_el = container.select_one(".alt-agenda-speaker-company")
            company = company_el.get_text(strip=True) if company_el else None

            profile_url = None
            parent_a = name_el.find_parent("a")
            if parent_a:
                href = parent_a.get("href")
                if href:
                    if href.startswith("/"):
                        profile_url = f"https://fall.shoptalk.com{href}"
                    else:
                        profile_url = href

            sp = empty_speaker(name)
            sp["title"] = title
            sp["company"] = company
            sp["session_topic"] = session_topic
            sp["profile_url"] = profile_url
            speakers.append(sp)

    return speakers

