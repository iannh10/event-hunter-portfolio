"""
Money20/20 USA 2026 -- us.money2020.com/agenda/speakers

Next.js SPA — speakers load dynamically via client-side JS.
Requires Playwright (render=True). The page uses Emotion CSS-in-JS
with data-testid attributes and semantic class names.

Speaker cards are rendered as link elements within a grid layout.
Each card contains the speaker's name, title, and company.
"""
from bs4 import BeautifulSoup
from .base import EventMeta, empty_speaker

EVENT = EventMeta(
    event_id="money2020_usa_2026",
    name="Money20/20 USA 2026",
    dates="Oct 18-21, 2026",
    location="Las Vegas, NV (The Venetian)",
    focus_area="Fintech, payments, financial services marketing",
    est_attendees="10,000+",
    lineup_status="Partial lineup",
    speaker_source_url="https://us.money2020.com/agenda/speakers",
    event_url="https://us.money2020.com/",
    notes="Premier fintech/payments event. Speaker list continuously evolving as event approaches.",
    render=True,
    # No wait_selector — the SPA loads speakers asynchronously after page load;
    # time-based wait (default 3s) is more reliable than guessing CSS selectors.
)


def scrape(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    speakers = []
    seen = set()

    # Speaker cards are <a> tags linking to /agenda/speakers/<slug>
    # Each card's text content follows the pattern:
    #   [badge, name, badge, name, title, company]
    # where badge is e.g. "Keynote" and name/title/company repeat for
    # the card header vs. the detail section.
    cards = soup.select("a[href*='/agenda/speakers/']")

    for card in cards:
        texts = [t.strip() for t in card.stripped_strings if t.strip()]
        if len(texts) < 2:
            continue

        # The name typically appears at index 1 (after badge like "Keynote")
        # but if there's no badge, it's at index 0.
        # Find the first text that looks like a name (not a badge keyword)
        badges = {"keynote", "speaker", "panelist", "moderator", "fireside", "featured"}
        name = None
        title = None
        company = None

        # Walk through texts to find name (first non-badge text)
        name_idx = 0
        for i, t in enumerate(texts):
            if t.lower() not in badges:
                name = t
                name_idx = i
                break

        if not name:
            continue

        # After the name, skip any duplicates of badge/name and look for title/company
        # Pattern: [...badge, name, ...badge, name, title, company]
        remaining = []
        for t in texts[name_idx + 1:]:
            if t.lower() in badges or t == name:
                continue
            remaining.append(t)

        if len(remaining) >= 2:
            title = remaining[0]
            company = remaining[1]
        elif len(remaining) == 1:
            title = remaining[0]

        name_lower = name.lower()
        if name_lower in seen:
            continue
        seen.add(name_lower)

        # Build profile URL
        href = card.get("href", "")
        profile_url = None
        if href:
            if href.startswith("/"):
                profile_url = f"https://us.money2020.com{href}"
            else:
                profile_url = href

        sp = empty_speaker(name)
        sp["title"] = title
        sp["company"] = company
        sp["profile_url"] = profile_url
        speakers.append(sp)

    return speakers
