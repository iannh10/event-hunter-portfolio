"""
CPG operations, planning, and supply-chain events.

This module extends the original beauty/packaging coverage into the operating
functions where marketing, operations, and transformation teams can be relevant: S&OP/IBP, demand and
supply planning, forecasting, inventory, logistics, procurement, and enterprise
transformation.

Two events have verified speaker markup and use the parser below:
  - IBF Orlando: structured `.event-speaker-name` cards
  - Gartner Supply Chain Planning Summit: rendered `h3` speaker names

The remaining events are intentionally metadata-only until their public
speaker/exhibitor markup is verified. They still belong in the tracker because
their attendees are high-value CPG, retail, and supply-chain decision-makers.
"""
from bs4 import BeautifulSoup

from .base import EventMeta, empty_speaker


IBF_ORLANDO_2026 = EventMeta(
    event_id="ibf_orlando_2026",
    name="IBF Business Planning, Forecasting & S&OP/IBP Conference",
    dates="Oct 20-23, 2026",
    location="Orlando, FL",
    focus_area=(
        "CPG operations / S&OP, IBP, demand planning, supply planning, "
        "forecasting, inventory"
    ),
    est_attendees="Global brands across CPG, food & beverage, retail, and manufacturing",
    lineup_status="Confirmed lineup",
    speaker_source_url="https://ibf.org/events/orlando2026",
    event_url="https://ibf.org/events/orlando2026",
    notes=(
        "High-fit planning and business-process event. Official speaker lineup includes "
        "Walmart, Bumble Bee Foods, Mondelez, and leaders covering S&OP, inventory, "
        "forecasting, analytics, and planning transformation."
    ),
    render=False,
)


GARTNER_SUPPLY_CHAIN_PLANNING_2026 = EventMeta(
    event_id="gartner_supply_chain_planning_2026",
    name="Gartner Supply Chain Planning Summit",
    dates="Nov 2-3, 2026",
    location="Denver, CO",
    focus_area=(
        "Supply chain planning / AI, demand forecasting, scenario planning, "
        "planning transformation"
    ),
    est_attendees="Supply chain planning executives and technology leaders",
    lineup_status="Confirmed lineup",
    speaker_source_url=(
        "https://www.gartner.com/en/conferences/na/"
        "supply-chain-planning-us/speakers"
    ),
    event_url="https://www.gartner.com/en/conferences/na/supply-chain-planning-us",
    notes=(
        "Strong fit for analytics and decision-support positioning. Topics include AI, "
        "advanced analytics, demand forecasting, scenario planning, and planning "
        "transformation; the page also references Church & Dwight planning leadership."
    ),
    render=True,
    wait_selector="h3",
)


CSCMP_EDGE_2026 = EventMeta(
    event_id="cscmp_edge_2026",
    name="CSCMP EDGE Supply Chain Conference & Exhibition",
    dates="Oct 4-7, 2026",
    location="Nashville, TN",
    focus_area=(
        "CPG / supply chain operations, logistics, network design, fulfillment, "
        "resilience"
    ),
    est_attendees="Global supply chain leaders, practitioners, and solution providers",
    lineup_status="Partial lineup",
    speaker_source_url="",
    event_url="https://www.cscmpedge.org/website/91603/home",
    notes=(
        "Track for operations and transformation buyers. The official page names an "
        "Estée Lauder global operations leader among the keynote speakers, but the "
        "public page does not expose stable speaker-card selectors yet."
    ),
    render=False,
)


PLMA_PRIVATE_LABEL_2026 = EventMeta(
    event_id="plma_private_label_2026",
    name="PLMA 2026 Private Label Trade Show",
    dates="Nov 15-17, 2026",
    location="Chicago, IL (Donald E. Stephens Convention Center)",
    focus_area=(
        "Private-label CPG, retailer sourcing, procurement, product development, "
        "packaging, supplier collaboration"
    ),
    est_attendees="1,900+ exhibiting companies in 2025; major retail and wholesale buyers",
    lineup_status="Unconfirmed",
    speaker_source_url="",
    event_url="https://www.plma.com/events",
    notes=(
        "Buyer-heavy private-label event spanning food, beverage, beauty, personal care, "
        "household, pet, and general merchandise. Treat as a sourcing and process-intelligence "
        "event rather than a speaker conference."
    ),
    render=False,
)


CGF_GLOBAL_SUMMIT_2027 = EventMeta(
    event_id="cgf_global_summit_2027",
    name="Consumer Goods Forum Global Summit",
    dates="Jun 8-11, 2027",
    location="San Francisco, CA",
    focus_area=(
        "CPG executive transformation, AI, supply-chain resilience, sustainability, "
        "retail-manufacturer collaboration"
    ),
    est_attendees="1,000+ participants, 130+ CEOs, 400+ companies",
    lineup_status="Unconfirmed",
    speaker_source_url="",
    event_url="https://www.theconsumergoodsforum.com/event/global-summit/",
    notes=(
        "High-seniority CPG and retail forum. The 2027 event is announced, but its public "
        "programme and speaker lineup are not yet available."
    ),
    render=False,
)


SCRAPABLE_EVENTS = [IBF_ORLANDO_2026, GARTNER_SUPPLY_CHAIN_PLANNING_2026]
TRACKING_EVENTS = [
    CSCMP_EDGE_2026,
    PLMA_PRIVATE_LABEL_2026,
    CGF_GLOBAL_SUMMIT_2027,
]


def _add_speaker(speakers: list[dict], seen: set[str], name: str, title=None, company=None):
    name = " ".join(name.split())
    if not name or name.lower() in seen:
        return
    seen.add(name.lower())
    speaker = empty_speaker(name)
    speaker["title"] = title
    speaker["company"] = company
    speakers.append(speaker)


def scrape(html: str) -> list[dict]:
    """Parse the verified IBF and Gartner speaker-page patterns."""
    soup = BeautifulSoup(html, "html.parser")
    speakers: list[dict] = []
    seen: set[str] = set()

    for card in soup.select(".event-speaker-name"):
        name = card.get_text(" ", strip=True)
        parent = card.parent
        company_el = parent.select_one(".wei-medium")
        title_el = parent.select_one(".font-italic")
        _add_speaker(
            speakers,
            seen,
            name,
            title=title_el.get_text(" ", strip=True) if title_el else None,
            company=company_el.get_text(" ", strip=True) if company_el else None,
        )

    for heading in soup.select("h3"):
        name = heading.get_text(" ", strip=True)
        # Gartner's public speaker page uses h3 for people; reject long
        # headings so a future page chrome change does not create fake leads.
        if (
            1 < len(name.split()) <= 6
            and len(name) <= 80
            and not name.lower().startswith(("explore ", "view ", "learn ", "join ", "register "))
        ):
            _add_speaker(speakers, seen, name)

    return speakers


def scrape_metadata_only(_: str) -> list[dict]:
    """Explicit no-op for events whose public speaker data is not ready."""
    return []
