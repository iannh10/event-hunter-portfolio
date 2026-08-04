import re
from bs4 import BeautifulSoup
from .base import AggregatorMeta, EventMeta

AGGREGATOR = AggregatorMeta(
    aggregator_id="wikipedia_tech_confs",
    name="Marketing & Commerce Conference Discovery",
    source_url="https://en.wikipedia.org/wiki/List_of_computer_science_conferences",
    focus_area="U.S. Marketing, Retail, CPG, Commerce, Martech",
    render=False, 
    wait_selector=None
)

# The source page is broad and currently starts with academic computer-science
# conferences.  Require a project-relevant signal before an item is promoted
# into the production event table; candidates that fail this check remain in
# the source page and can be reviewed manually later.
RELEVANT_NAME_TERMS = (
    "marketing", "retail", "commerce", "e-commerce", "ecommerce", "martech",
    "advertising", "brand", "customer", "sales", "content", "social", "media",
    "seo", "crm", "grocery", "food", "consumer", "supply chain", "packaging",
    "beauty", "cosmetic", "digital", "b2b", "customer experience", "loyalty",
)

MAX_DISCOVERED_EVENTS = 100


def is_relevant_candidate(name: str) -> bool:
    name = " ".join(name.casefold().split())
    return any(term in name for term in RELEVANT_NAME_TERMS)

def scrape_events(html: str) -> list[EventMeta]:
    soup = BeautifulSoup(html, "html.parser")
    events = []
    
    # On Wikipedia, conferences are usually in lists (<li>) with links
    # inside the main content area (#mw-content-text).
    content = soup.select_one("#mw-content-text")
    if not content:
        return events
        
    items = content.select("li")
    
    count = 0
    for item in items:
        link = item.select_one("a")
        if not link:
            continue
            
        name = link.get_text(strip=True)
        # Skip small links or citations
        if len(name) < 5 or "[" in name:
            continue
        if not is_relevant_candidate(name):
            continue
            
        event_url = link.get("href", "")
        if event_url.startswith("/wiki/"):
            event_url = "https://en.wikipedia.org" + event_url
            
        slug = re.sub(r'[^a-z0-9]+', '_', name.lower()).strip('_')
        event_id = f"wiki_conf_{slug}"
        
        events.append(EventMeta(
            event_id=event_id,
            name=name,
            dates="TBD 2026",
            location="Various",
            focus_area="Tech",
            est_attendees="Unknown",
            lineup_status="Unconfirmed", 
            speaker_source_url="",
            event_url=event_url,
            notes="Auto-discovered via Wikipedia aggregator.",
            render=False 
        ))
        
        count += 1
        if count >= MAX_DISCOVERED_EVENTS:
            break
            
    return events
