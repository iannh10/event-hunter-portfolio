"""Directory-backed discovery for U.S. marketing and commerce events.

This adapter intentionally fetches only known directory/index pages listed in
``config/discovery.yml``. It does not call a search engine API. Every candidate
must have a real upcoming date and a determinable U.S. location before it is
returned to the production runner.
"""

from __future__ import annotations

import hashlib
import logging
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlparse

import yaml
from bs4 import BeautifulSoup, NavigableString, Tag

from date_utils import parse_event_date as _parse_event_date
from event_validation import is_us_location as _is_us_location
from .base import AggregatorMeta, EventMeta


logger = logging.getLogger("scraper.confs_tech_aggregator")

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = Path(
    os.getenv("EVENT_HUNTER_DISCOVERY_CONFIG", str(PROJECT_ROOT / "config" / "discovery.yml"))
).expanduser()

EXCLUDE_PATTERNS = (
    "acm", "ieee", "siggraph", "usenix", "springer", "elsevier",
    "proceedings", "symposium on", "workshop on",
    "international conference on", "joint conference on",
    "annual meeting of", "society for", "association for computing",
    "journal", "peer-review", "call for papers", "cfp",
    "doctoral", "postdoc", "academic", "scholarly", "research track",
)

RELEVANT_NAME_TERMS = (
    "marketing", "retail", "commerce", "e-commerce", "ecommerce", "martech",
    "advertising", "brand", "customer", "sales", "content", "social", "media",
    "seo", "crm", "grocery", "food", "consumer", "supply chain", "packaging",
    "beauty", "cosmetic", "digital", "b2b", "experience", "loyalty", "expo",
    "trade show", "tradeshow", "data", "programmatic", "email", "video",
    "performance", "out of home", "automotive", "beverage", "beer", "bevnet",
    "nosh", "brewbound",
)
INDUSTRY_RELEVANCE_TERMS = {
    "healthcare": (
        "health", "hospital", "medical", "healthcare", "clinical", "pharma",
        "biotech", "patient", "provider", "payer", "digital health",
    ),
    "technology": (
        "tech", "software", "cloud", "ai", "artificial intelligence", "cyber",
        "developer", "data", "saas", "startup", "innovation", "security",
    ),
    "ecommerce": (
        "commerce", "ecommerce", "e-commerce", "retail", "shop", "seller",
        "marketplace", "dtc", "digital marketing", "customer experience",
    ),
}

CONFERENCE_TERMS = (
    "conference", "summit", "expo", "exposition", "trade show", "tradeshow",
    "congress", "convention", "forum", "festival", "show",
)

US_STATE_NAMES = (
    "Alabama", "Alaska", "Arizona", "Arkansas", "California", "Colorado",
    "Connecticut", "Delaware", "Florida", "Georgia", "Hawaii", "Idaho",
    "Illinois", "Indiana", "Iowa", "Kansas", "Kentucky", "Louisiana",
    "Maine", "Maryland", "Massachusetts", "Michigan", "Minnesota",
    "Mississippi", "Missouri", "Montana", "Nebraska", "Nevada",
    "New Hampshire", "New Jersey", "New Mexico", "New York", "North Carolina",
    "North Dakota", "Ohio", "Oklahoma", "Oregon", "Pennsylvania",
    "Rhode Island", "South Carolina", "South Dakota", "Tennessee", "Texas",
    "Utah", "Vermont", "Virginia", "Washington", "West Virginia", "Wisconsin",
    "Wyoming", "District of Columbia",
)
US_STATE_ABBREVIATIONS = {
    "AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "FL", "GA", "HI", "ID",
    "IL", "IN", "IA", "KS", "KY", "LA", "ME", "MD", "MA", "MI", "MN", "MS",
    "MO", "MT", "NE", "NV", "NH", "NJ", "NM", "NY", "NC", "ND", "OH", "OK",
    "OR", "PA", "RI", "SC", "SD", "TN", "TX", "UT", "VT", "VA", "WA", "WV",
    "WI", "WY", "DC",
}

MEDIAPOST_EVENT_HOST = "events.mediapost.com"
MEDIAPOST_CITY_STATES = {
    "austin": "TX",
    "chicago": "IL",
    "clearwater": "FL",
    "deer valley": "UT",
    "lake tahoe": "CA",
    "los angeles": "CA",
    "la": "CA",
    "naples": "FL",
    "napa": "CA",
    "new orleans": "LA",
    "new york": "NY",
    "nyc": "NY",
    "nashville": "TN",
    "olympic valley": "CA",
    "park city": "UT",
    "santa barbara": "CA",
    "savannah": "GA",
    "scottsdale": "AZ",
    "washington": "DC",
}

MONTHS = {
    name.casefold(): index
    for index, name in enumerate(
        ("January", "February", "March", "April", "May", "June", "July",
         "August", "September", "October", "November", "December"),
        start=1,
    )
}
MONTH_ALIASES = {name[:3].casefold(): number for name, number in MONTHS.items()}
MONTH_PATTERN = (
    r"January|February|March|April|May|June|July|August|September|October|"
    r"November|December|Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec"
)
DATE_PATTERN = re.compile(
    rf"\b(?P<month>{MONTH_PATTERN})\s+(?P<day>\d{{1,2}})"
    rf"(?:\s*[-–]\s*(?:{MONTH_PATTERN}\s+)?\d{{1,2}})?"
    rf",?\s+(?P<year>20\d{{2}})\b",
    re.IGNORECASE,
)
MONTH_YEAR_PATTERN = re.compile(
    rf"\b(?P<month>{MONTH_PATTERN})\s+(?P<year>20\d{{2}})\b", re.IGNORECASE
)
ISO_DATE_PATTERN = re.compile(r"\b20\d{2}-\d{2}-\d{2}\b")
NUMERIC_DATE_PATTERN = re.compile(r"\b\d{1,2}[/-]\d{1,2}[/-]20\d{2}\b")


def _normalize(value: str | None) -> str:
    return " ".join(str(value or "").casefold().split()).strip()


def _load_config() -> dict:
    if not CONFIG_PATH.exists():
        raise FileNotFoundError(f"Discovery config not found: {CONFIG_PATH}")
    with CONFIG_PATH.open("r", encoding="utf-8") as handle:
        config = yaml.safe_load(handle) or {}
    if not isinstance(config, dict) or not isinstance(config.get("aggregators"), list):
        raise ValueError("Discovery config must contain an aggregators list")
    return config


def _aggregator_configs() -> list[dict]:
    config = _load_config()
    result = []
    for item in config["aggregators"]:
        aggregator_id = str(item.get("aggregator_id") or "").strip()
        source_urls = tuple(str(url).strip() for url in item.get("source_urls", ()) if str(url).strip())
        if not aggregator_id or not source_urls:
            raise ValueError("Every discovery aggregator needs an aggregator_id and source_urls")
        result.append({
            **item,
            "aggregator_id": aggregator_id,
            "source_urls": source_urls,
            "industry": str(item.get("industry") or "general"),
        })
    return result


def _aggregator_meta(config: dict) -> AggregatorMeta:
    return AggregatorMeta(
        aggregator_id=str(config["aggregator_id"]),
        name=str(config["name"]),
        focus_area=str(config["focus_area"]),
        source_urls=tuple(config["source_urls"]),
        industry=str(config["industry"]),
    )


_CONFIGS = _aggregator_configs()
AGGREGATORS = [_aggregator_meta(config) for config in _CONFIGS]
AGGREGATOR = next(
    aggregator for aggregator in AGGREGATORS
    if aggregator.aggregator_id == "marketing_conf_directory"
)


def _log_rejection(name: str, reason: str, source_url: str) -> None:
    logger.warning(
        "Rejected discovery candidate %r from %s: %s",
        name or "<unnamed>", source_url or "<unknown source>", reason,
    )


def academic_exclusion_reason(name: str, source_text: str = "") -> str | None:
    """Return the first academic-pattern match, if any."""
    normalized_name = _normalize(name)
    normalized_source = _normalize(source_text)
    for pattern in EXCLUDE_PATTERNS:
        if pattern in normalized_name or pattern in normalized_source:
            return pattern
    return None


def is_relevant_candidate(name: str, source_text: str = "", industry: str = "marketing") -> bool:
    normalized = f"{_normalize(name)} {_normalize(source_text)}"
    terms = INDUSTRY_RELEVANCE_TERMS.get(industry, RELEVANT_NAME_TERMS)
    return any(term in normalized for term in terms)


def _month_number(value: str) -> int:
    normalized = value.casefold()
    return MONTHS.get(normalized) or MONTH_ALIASES[normalized[:3]]


def parse_event_date(value: str | None) -> datetime | None:
    """Parse a concrete date from directory text; return None on failure."""
    return _parse_event_date(value)


def _extract_date_text(container: Tag) -> str:
    for time_tag in container.select("time[datetime]"):
        value = time_tag.get("datetime", "").strip()
        if parse_event_date(value):
            return value
    text = container.get_text(" ", strip=True)
    for pattern in (DATE_PATTERN, NUMERIC_DATE_PATTERN, ISO_DATE_PATTERN, MONTH_YEAR_PATTERN):
        match = pattern.search(text)
        if match:
            return match.group(0)
    return ""


def parse_location(value: str | None) -> str | None:
    """Extract a city/region or explicit country marker from directory text."""
    text = " ".join(str(value or "").split())
    if not text:
        return None
    state_pattern = "|".join(sorted(US_STATE_NAMES, key=len, reverse=True))
    match = re.search(
        rf"\b([A-Z][A-Za-z0-9 .&'’/-]{{1,60}}),\s*({state_pattern}|[A-Z]{{2}})\b",
        text,
    )
    if match:
        return " ".join(match.group(0).split())
    if _is_us_location(text):
        return "United States"
    return None


def is_us_location(value: str | None) -> bool:
    return _is_us_location(value)


def _event_container(link: Tag) -> Tag:
    node: Tag | None = link
    for _ in range(5):
        if not node or not isinstance(node, Tag):
            break
        classes = " ".join(node.get("class", []))
        if node.name in {"article", "li", "tr"} or re.search(r"event|conference|listing|card", classes, re.I):
            return node
        node = node.parent if isinstance(node.parent, Tag) else None
    return link.parent if isinstance(link.parent, Tag) else link


def _canonical_event_url(href: str, source_url: str) -> str:
    if not href.strip():
        return ""
    candidate = urljoin(source_url, href.strip())
    parsed = urlparse(candidate)
    if parsed.scheme not in {"http", "https"}:
        return ""
    if parsed.netloc.casefold() == MEDIAPOST_EVENT_HOST:
        path = re.sub(r"^/event/", "/", parsed.path)
        path = re.sub(r"/(?:home|summary)/?$", "", path)
        candidate = parsed._replace(path=path, query="", fragment="").geturl()
    return candidate


def _event_id(name: str, event_url: str, event_date: str = "") -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", name.casefold()).strip("_")[:56]
    digest = hashlib.sha1(f"{event_url}|{event_date}".encode("utf-8")).hexdigest()[:12]
    return f"directory_conf_{slug or 'candidate'}_{digest}"


def _is_mediapost_source(source_url: str) -> bool:
    return urlparse(source_url).netloc.casefold() in {"mediapost.com", "www.mediapost.com"}


def _mediapost_name(link: Tag) -> str:
    """Get the event title without the date/location annotation in the link."""
    copy = BeautifulSoup(str(link), "html.parser")
    for tag in copy.select("em, time"):
        tag.decompose()
    return " ".join(copy.get_text(" ", strip=True).split())


def _mediapost_year(soup: BeautifulSoup, source_url: str) -> str:
    heading = soup.find(["h1", "title"])
    heading_text = heading.get_text(" ", strip=True) if heading else ""
    match = re.search(r"\b(20\d{2})\b", f"{heading_text} {source_url}")
    return match.group(1) if match else ""


def _mediapost_date_text_value(value: str, year: str) -> str:
    text = " ".join(str(value or "").split())
    for pattern in (DATE_PATTERN, NUMERIC_DATE_PATTERN, ISO_DATE_PATTERN, MONTH_YEAR_PATTERN):
        match = pattern.search(text)
        if match:
            return match.group(0)
    if not year:
        return ""
    match = re.search(
        rf"\b(?P<month>{MONTH_PATTERN})\s+\d{{1,2}}"
        rf"(?:\s*(?:[-–+&]|through|to)\s*(?:{MONTH_PATTERN}\s+)?\d{{1,2}})?\b",
        text,
        re.IGNORECASE,
    )
    return f"{match.group(0)}, {year}" if match else ""


def _mediapost_date_text(container: Tag, year: str) -> str:
    return _mediapost_date_text_value(container.get_text(" ", strip=True), year)


def _mediapost_location(value: str | None) -> str | None:
    text = " ".join(str(value or "").split())
    if not text or re.search(r"location\s*(?:tba|tbd|to be announced)", text, re.IGNORECASE):
        return None
    location = parse_location(text)
    if location:
        return location
    for city, state in sorted(MEDIAPOST_CITY_STATES.items(), key=lambda item: len(item[0]), reverse=True):
        if re.search(rf"\b{re.escape(city)}\b", text, re.IGNORECASE):
            return f"{city.title()}, {state}"
    return None


def _scrape_cpgmedia_events(
    soup: BeautifulSoup, source_url: str, aggregator: AggregatorMeta
) -> list[EventMeta]:
    """Parse CPG Media's first-party event cards."""
    events: list[EventMeta] = []
    today = datetime.now(timezone.utc).date()
    max_events = max(1, int(os.getenv("EVENT_DISCOVERY_MAX_EVENTS", "100")))
    for card in soup.select(".upcoming-event_div"):
        title = card.find(["h5", "h6"])
        register_link = card.find("a", href=True)
        if not title or not register_link:
            continue
        name = " ".join(title.get_text(" ", strip=True).split())
        event_url = _canonical_event_url(register_link.get("href", ""), source_url)
        fields = [p.get_text(" ", strip=True) for p in card.select(".date-location_div p")]
        date_text = fields[0] if fields else ""
        location_text = fields[1] if len(fields) > 1 else ""
        academic_reason = academic_exclusion_reason(name, f"{date_text} {location_text}")
        if academic_reason:
            _log_rejection(name, f"academic exclusion pattern: {academic_reason}", source_url)
            continue
        if not is_relevant_candidate(name, f"{date_text} {location_text}", aggregator.industry):
            _log_rejection(name, "not relevant to the configured marketing/commerce scope", source_url)
            continue
        event_date = parse_event_date(date_text)
        if not event_date:
            _log_rejection(name, "no parseable event date", source_url)
            continue
        if event_date.date() < today:
            _log_rejection(name, f"event date is in the past: {event_date.date().isoformat()}", source_url)
            continue
        location = parse_location(location_text)
        if not location or not is_us_location(location):
            _log_rejection(name, f"no determinable U.S. location: {location_text or '<empty>'}", source_url)
            continue
        events.append(EventMeta(
            event_id=_event_id(name, event_url, event_date.date().isoformat()),
            name=name,
            dates=date_text,
            location=location,
            focus_area=aggregator.focus_area,
            est_attendees="Not specified",
            lineup_status="Unconfirmed",
            speaker_source_url="",
            event_url=event_url,
            notes=f"Directory candidate fetched from {source_url}.",
            render=False,
            region="US",
            directory_type="speakers",
            directory_source_url=source_url,
            industry=aggregator.industry,
        ))
        if len(events) >= max_events:
            break
    logger.info(
        "CPG Media discovery from %s retained %d verified upcoming U.S. candidates",
        source_url, len(events),
    )
    return events


def _scrape_mediapost_events(
    soup: BeautifulSoup, source_url: str, aggregator: AggregatorMeta
) -> list[EventMeta]:
    """Parse MediaPost's upcoming cards and calendar rows."""
    events: list[EventMeta] = []
    seen_urls: set[str] = set()
    year = _mediapost_year(soup, source_url)
    today = datetime.now(timezone.utc).date()
    max_events = max(1, int(os.getenv("EVENT_DISCOVERY_MAX_EVENTS", "100")))

    candidates: list[tuple[Tag, str, str, str]] = []
    for link in soup.select("a[href]"):
        event_url = _canonical_event_url(link.get("href", ""), source_url)
        if urlparse(event_url).netloc.casefold() != MEDIAPOST_EVENT_HOST:
            continue
        if "events_upcoming" not in link.get("onclick", ""):
            continue
        parent = link.parent if isinstance(link.parent, Tag) else link
        candidates.append((link, _mediapost_name(link), _mediapost_date_text(parent, year), parent.get_text(" ", strip=True)))

    calendar = soup.select_one("#events_calendar")
    if calendar:
        for link in calendar.select("a[href]"):
            event_url = _canonical_event_url(link.get("href", ""), source_url)
            if urlparse(event_url).netloc.casefold() != MEDIAPOST_EVENT_HOST:
                continue
            item = link
            while isinstance(item.parent, Tag) and item.parent is not calendar:
                item = item.parent
            try:
                item_index = next(index for index, child in enumerate(calendar.contents) if child is item)
            except StopIteration:
                continue
            previous = calendar.contents[item_index - 1] if item_index else ""
            following = calendar.contents[item_index + 1] if item_index + 1 < len(calendar.contents) else ""
            date_fragment = previous.get_text(" ", strip=True) if isinstance(previous, Tag) else str(previous).strip()
            location_fragment = following.get_text(" ", strip=True) if isinstance(following, Tag) else str(following).strip()
            candidates.append((link, _mediapost_name(link), _mediapost_date_text_value(date_fragment, year), f"{date_fragment} {location_fragment}"))

    for link, name, date_text, source_text in candidates:
        event_url = _canonical_event_url(link.get("href", ""), source_url)
        if len(name) < 5:
            _log_rejection(name, "candidate name is too short", source_url)
            continue
        if event_url in seen_urls:
            _log_rejection(name, "duplicate event URL", source_url)
            continue

        academic_reason = academic_exclusion_reason(name, source_text)
        if academic_reason:
            _log_rejection(name, f"academic exclusion pattern: {academic_reason}", source_url)
            continue
        if not is_relevant_candidate(name, source_text, aggregator.industry):
            _log_rejection(name, "not relevant to the configured marketing/commerce scope", source_url)
            continue
        if not any(term in _normalize(f"{name} {source_text}") for term in CONFERENCE_TERMS):
            _log_rejection(name, "does not look like a conference or trade show", source_url)
            continue

        event_date = parse_event_date(date_text)
        if not event_date:
            _log_rejection(name, "no parseable event date", source_url)
            continue
        if event_date.date() < today:
            _log_rejection(name, f"event date is in the past: {event_date.date().isoformat()}", source_url)
            continue

        location = _mediapost_location(source_text)
        if not location:
            _log_rejection(name, "no determinable location", source_url)
            continue
        if not is_us_location(location):
            _log_rejection(name, f"non-U.S. location: {location}", source_url)
            continue

        seen_urls.add(event_url)
        events.append(EventMeta(
            event_id=_event_id(name, event_url, event_date.date().isoformat()),
            name=name,
            dates=date_text,
            location=location,
            focus_area=aggregator.focus_area,
            est_attendees="Not specified",
            lineup_status="Unconfirmed",
            speaker_source_url="",
            event_url=event_url,
            notes=f"Directory candidate fetched from {source_url}.",
            render=False,
            region="US",
            directory_type="speakers",
            directory_source_url=source_url,
            industry=aggregator.industry,
        ))
        if len(events) >= max_events:
            break

    logger.info(
        "MediaPost discovery from %s retained %d verified upcoming U.S. candidates",
        source_url, len(events),
    )
    return events


def scrape_events(
    html: str, source_url: str = "", aggregator: AggregatorMeta | None = None
) -> list[EventMeta]:
    """Parse configured directory HTML into verified, upcoming U.S. events."""
    aggregator = aggregator or AGGREGATOR
    soup = BeautifulSoup(html, "html.parser")
    if urlparse(source_url).netloc.casefold() == "www.cpgmedia.com":
        return _scrape_cpgmedia_events(soup, source_url, aggregator)
    if _is_mediapost_source(source_url):
        return _scrape_mediapost_events(soup, source_url, aggregator)
    events: list[EventMeta] = []
    seen_urls: set[str] = set()
    max_events = max(1, int(os.getenv("EVENT_DISCOVERY_MAX_EVENTS", "100")))
    today = datetime.now(timezone.utc).date()

    for link in soup.select("a[href]"):
        name = " ".join(link.get_text(" ", strip=True).split())
        event_url = _canonical_event_url(link.get("href", ""), source_url)
        if len(name) < 5:
            _log_rejection(name, "candidate name is too short", source_url)
            continue
        if not event_url:
            _log_rejection(name, "candidate has no usable event URL", source_url)
            continue
        if event_url in seen_urls:
            _log_rejection(name, "duplicate event URL", source_url)
            continue
        container = _event_container(link)
        source_text = container.get_text(" ", strip=True)

        academic_reason = academic_exclusion_reason(name, source_text)
        if academic_reason:
            _log_rejection(name, f"academic exclusion pattern: {academic_reason}", source_url)
            continue
        if not is_relevant_candidate(name, source_text, aggregator.industry):
            _log_rejection(name, "not relevant to the configured marketing/commerce scope", source_url)
            continue
        if not any(term in _normalize(source_text) for term in CONFERENCE_TERMS):
            _log_rejection(name, "does not look like a conference or trade show", source_url)
            continue

        date_text = _extract_date_text(container)
        event_date = parse_event_date(date_text)
        if not event_date:
            _log_rejection(name, "no parseable event date", source_url)
            continue
        if event_date.date() < today:
            _log_rejection(name, f"event date is in the past: {event_date.date().isoformat()}", source_url)
            continue

        location = parse_location(source_text)
        if not location:
            _log_rejection(name, "no determinable location", source_url)
            continue
        if not is_us_location(location):
            _log_rejection(name, f"non-U.S. location: {location}", source_url)
            continue

        seen_urls.add(event_url)
        events.append(EventMeta(
            event_id=_event_id(name, event_url),
            name=name,
            dates=date_text,
            location=location,
            focus_area=aggregator.focus_area,
            est_attendees="Not specified",
            lineup_status="Unconfirmed",
            speaker_source_url="",
            event_url=event_url,
            notes=f"Directory candidate fetched from {source_url}.",
            render=False,
            region="US",
            directory_type="speakers",
            directory_source_url=source_url,
            industry=aggregator.industry,
        ))
        if len(events) >= max_events:
            break

    logger.info(
        "Directory discovery from %s retained %d verified upcoming U.S. candidates",
        source_url or "<fixture>", len(events),
    )
    return events
