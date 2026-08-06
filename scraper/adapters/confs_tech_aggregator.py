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
from bs4 import BeautifulSoup, Tag

from .base import AggregatorMeta, EventMeta


logger = logging.getLogger("scraper.confs_tech_aggregator")

PROJECT_ROOT = Path(__file__).resolve().parents[2]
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
    "trade show", "tradeshow",
)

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


def _aggregator_config() -> dict:
    config = _load_config()
    for item in config["aggregators"]:
        if item.get("aggregator_id") == "marketing_conf_directory":
            source_urls = tuple(str(url).strip() for url in item.get("source_urls", ()) if str(url).strip())
            if not source_urls:
                raise ValueError("marketing_conf_directory has no source_urls")
            return {**item, "source_urls": source_urls}
    raise ValueError("marketing_conf_directory is missing from discovery config")


_CONFIG = _aggregator_config()
AGGREGATOR = AggregatorMeta(
    aggregator_id=str(_CONFIG["aggregator_id"]),
    name=str(_CONFIG["name"]),
    focus_area=str(_CONFIG["focus_area"]),
    source_urls=tuple(_CONFIG["source_urls"]),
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


def is_relevant_candidate(name: str, source_text: str = "") -> bool:
    normalized = f"{_normalize(name)} {_normalize(source_text)}"
    return any(term in normalized for term in RELEVANT_NAME_TERMS)


def _month_number(value: str) -> int:
    normalized = value.casefold()
    return MONTHS.get(normalized) or MONTH_ALIASES[normalized[:3]]


def parse_event_date(value: str | None) -> datetime | None:
    """Parse a concrete date from directory text; return None on failure."""
    text = " ".join(str(value or "").split())
    if not text:
        return None

    match = ISO_DATE_PATTERN.search(text)
    if match:
        try:
            return datetime.strptime(match.group(), "%Y-%m-%d")
        except ValueError:
            return None

    match = NUMERIC_DATE_PATTERN.search(text)
    if match:
        for fmt in ("%m/%d/%Y", "%m-%d-%Y", "%d/%m/%Y", "%d-%m-%Y"):
            try:
                return datetime.strptime(match.group(), fmt)
            except ValueError:
                continue
        return None

    match = DATE_PATTERN.search(text)
    if match:
        try:
            return datetime(
                int(match.group("year")),
                _month_number(match.group("month")),
                int(match.group("day")),
            )
        except (KeyError, ValueError):
            return None

    match = MONTH_YEAR_PATTERN.search(text)
    if match:
        try:
            return datetime(int(match.group("year")), _month_number(match.group("month")), 1)
        except (KeyError, ValueError):
            return None
    return None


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
    if re.search(r"\b(?:United States|U\.S\.A?\.?|USA)\b", text, re.IGNORECASE):
        return "United States"
    return None


def is_us_location(value: str | None) -> bool:
    normalized = " ".join(str(value or "").split())
    if re.search(r"\b(?:United States|U\.S\.A?\.?|USA)\b", normalized, re.IGNORECASE):
        return True
    state_pattern = "|".join(sorted(US_STATE_NAMES, key=len, reverse=True))
    return bool(
        re.search(rf",\s*(?:{state_pattern})\b", normalized)
        or re.search(rf",\s*(?:{'|'.join(sorted(US_STATE_ABBREVIATIONS))})\b", normalized)
    )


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
    return urljoin(source_url, href.strip()) if href.strip() else ""


def _event_id(name: str, event_url: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", name.casefold()).strip("_")[:56]
    digest = hashlib.sha1(event_url.encode("utf-8")).hexdigest()[:12]
    return f"directory_conf_{slug or 'candidate'}_{digest}"


def scrape_events(html: str, source_url: str = "") -> list[EventMeta]:
    """Parse configured directory HTML into verified, upcoming U.S. events."""
    soup = BeautifulSoup(html, "html.parser")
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
        if not is_relevant_candidate(name, source_text):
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
            focus_area=AGGREGATOR.focus_area,
            est_attendees="Not specified",
            lineup_status="Unconfirmed",
            speaker_source_url="",
            event_url=event_url,
            notes=f"Directory candidate fetched from {source_url}.",
            render=False,
            region="US",
            directory_type="speakers",
            directory_source_url=source_url,
        ))
        if len(events) >= max_events:
            break

    logger.info(
        "Directory discovery from %s retained %d verified upcoming U.S. candidates",
        source_url or "<fixture>", len(events),
    )
    return events
