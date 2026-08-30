"""
Adapter contract. Each site gets one adapter module in adapters/ implementing
`EVENT` (static metadata) and `scrape(html) -> list[dict]` (speaker extraction).

Adding a 12th site later means adding one file here and one line in
adapters/__init__.py's REGISTRY -- nothing else in the pipeline changes.
"""
from dataclasses import dataclass
from typing import Callable


@dataclass
class EventMeta:
    event_id: str            # stable slug, used as DB primary key -- never change once set
    name: str
    dates: str
    location: str
    focus_area: str
    est_attendees: str
    lineup_status: str       # "Confirmed lineup" / "Partial lineup" / "Unconfirmed"
    speaker_source_url: str  # the URL the scraper actually hits for speaker data
    event_url: str
    notes: str = ""
    render: bool = False     # True if the speaker page needs a JS-capable browser
    wait_selector: str | None = None  # CSS selector to wait for if render=True
    region: str = "US"       # "US" / "EMEA" / "Global" — used to filter exports
    directory_type: str = "speakers"  # "speakers" or "exhibitors"
    directory_source_url: str = ""     # public directory URL for non-speaker data
    industry: str = "general"          # targeting-profile industry tag


def empty_speaker(name: str) -> dict:
    """Helper so adapters can build minimal speaker dicts without typos in keys."""
    return {
        "name": name,
        "title": None,
        "company": None,
        "session_topic": None,
        "profile_url": None,
    }


@dataclass
class AggregatorMeta:
    aggregator_id: str
    name: str
    focus_area: str
    source_urls: tuple[str, ...] = ()
    # Kept for adapters written against the original single-source contract.
    source_url: str = ""
    render: bool = False
    wait_selector: str | None = None
    # Optional custom fetcher for non-HTTP directory sources.
    fetch_fn: Callable[[], str] | None = None
    industry: str = "general"
