import re
from bs4 import BeautifulSoup
from .base import AggregatorMeta, EventMeta

AGGREGATOR = AggregatorMeta(
    aggregator_id="wikipedia_tech_confs",
    name="Wikipedia Tech Conferences",
    source_url="https://en.wikipedia.org/wiki/List_of_computer_science_conferences",
    focus_area="Computer Science, Tech",
    render=False, 
    wait_selector=None
)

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
        if count >= 5: # Just grab the first 5 for the proof of concept
            break
            
    return events
