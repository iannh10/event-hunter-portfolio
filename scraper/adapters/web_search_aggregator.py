"""Search-provider-backed event discovery.

The discovery pass uses either Bing Web Search or Google Custom Search. Search
results are only candidates: a result must look like a conference/trade show,
must pass the strict Autodesk exclusion filter, and must pass an official-page
text check before it is promoted to the event table.

Configure one provider before running discovery:

    BING_SEARCH_API_KEY=... EVENT_SEARCH_PROVIDER=bing
    GOOGLE_SEARCH_API_KEY=... GOOGLE_CSE_ID=... EVENT_SEARCH_PROVIDER=google

When ``EVENT_SEARCH_PROVIDER=auto`` (the default), Bing is preferred and Google
is used when its key and CSE ID are available. No search request is made when
neither provider is configured.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import time
from datetime import datetime
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import requests
from bs4 import BeautifulSoup

from .base import AggregatorMeta, EventMeta


logger = logging.getLogger("scraper.web_search_aggregator")

BING_ENDPOINT = "https://api.bing.microsoft.com/v7.0/search"
GOOGLE_ENDPOINT = "https://www.googleapis.com/customsearch/v1"
REQUEST_TIMEOUT = 20

DEFAULT_QUERIES = (
    "marketing conference",
    "martech conference",
    "CPG conference",
    "retail technology summit",
    "ecommerce conference",
    "brand marketing conference",
    "packaging trade show",
    "beauty supply chain conference",
    "customer experience conference",
)

# These terms are added to provider queries and, more importantly, checked in
# the result metadata and the fetched event page. The page check is deliberately
# conservative: any positive match rejects the candidate.
AUTODESK_EXCLUSION_PATTERNS = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"\bautodesk\b",
        r"\bautocad\b",
        r"\brevit\b",
        r"\bfusion\s*360\b",
        r"\bautodesk\s+fusion\b",
        r"\bmaya\b",
        r"\b3ds\s*max\b",
        r"\barnold\b",
        r"\bshotgrid\b",
        r"\bflame\b",
        r"\binventor\b",
        r"\bmoldflow\b",
        r"\bvault\b",
        r"\bautodesk\s+platform\s+services\b",
        r"\bautodesk\s+construction\s+cloud\b",
        r"\bconstruction\s+cloud\b",
        r"\bbim\s*360\b",
        r"\bcivil\s*3d\b",
        r"\binfraworks\b",
        r"\bspacemaker\b",
        r"\bautodesk\s+docs\b",
        r"\bautodesk\s+forma\b",
    )
)

CONFERENCE_TERMS = (
    "conference",
    "summit",
    "expo",
    "exposition",
    "trade show",
    "tradeshow",
    "congress",
    "symposium",
    "convention",
    "forum",
    "festival",
)

EXCLUSION_QUERY_TERMS = (
    "Autodesk",
    "AutoCAD",
    "Revit",
    "Fusion 360",
    "Maya",
    "3ds Max",
    "Arnold",
    "ShotGrid",
    "Flame",
    "Inventor",
    "Moldflow",
    "Vault",
    "BIM 360",
    "Construction Cloud",
    "Civil 3D",
    "InfraWorks",
    "Forma",
)


class SearchConfigurationError(RuntimeError):
    """Raised when discovery has no usable search-provider configuration."""


def _env_int(name: str, default: int, minimum: int = 1) -> int:
    try:
        return max(minimum, int(os.getenv(name, str(default))))
    except ValueError:
        return default


def _env_bool(name: str, default: bool = True) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().casefold() not in {"0", "false", "no", "off"}


def _queries() -> list[str]:
    configured = os.getenv("EVENT_SEARCH_QUERIES", "").strip()
    if configured:
        values = re.split(r"[\n,]+", configured)
        queries = [" ".join(value.split()) for value in values if value.strip()]
    else:
        queries = list(DEFAULT_QUERIES)

    year = os.getenv("EVENT_SEARCH_YEAR", str(datetime.now().year)).strip()
    return [_with_exclusions(f"{query} {year}") for query in queries]


def _with_exclusions(query: str) -> str:
    negative_terms = []
    for term in EXCLUSION_QUERY_TERMS:
        if " " in term:
            negative_terms.append(f'-"{term}"')
        else:
            negative_terms.append(f"-{term}")
    return f"{query} {' '.join(negative_terms)}"


def _provider() -> str:
    requested = os.getenv("EVENT_SEARCH_PROVIDER", "auto").strip().casefold()
    bing_key = os.getenv("BING_SEARCH_API_KEY", "").strip()
    google_key = os.getenv("GOOGLE_SEARCH_API_KEY", "").strip()
    google_cse = os.getenv("GOOGLE_CSE_ID", "").strip()

    if requested not in {"auto", "bing", "google"}:
        raise SearchConfigurationError(
            "EVENT_SEARCH_PROVIDER must be 'auto', 'bing', or 'google'"
        )
    if requested == "bing":
        if not bing_key:
            raise SearchConfigurationError("BING_SEARCH_API_KEY is not set")
        return "bing"
    if requested == "google":
        if not google_key or not google_cse:
            raise SearchConfigurationError(
                "GOOGLE_SEARCH_API_KEY and GOOGLE_CSE_ID are required for Google search"
            )
        return "google"
    if bing_key:
        return "bing"
    if google_key and google_cse:
        return "google"
    raise SearchConfigurationError(
        "Configure BING_SEARCH_API_KEY or GOOGLE_SEARCH_API_KEY plus GOOGLE_CSE_ID "
        "before running event discovery"
    )


def _get_json(url: str, *, params: dict, headers: dict | None = None) -> dict:
    response = requests.get(
        url,
        params=params,
        headers=headers or {},
        timeout=REQUEST_TIMEOUT,
    )
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, dict):
        raise RuntimeError("Search provider returned a non-object JSON payload")
    return payload


def _bing_results(queries: list[str], max_per_query: int) -> list[dict]:
    key = os.environ["BING_SEARCH_API_KEY"]
    results = []
    for query in queries:
        payload = _get_json(
            BING_ENDPOINT,
            params={
                "q": query,
                "count": min(max_per_query, 50),
                "mkt": "en-US",
                "safeSearch": "Strict",
                "responseFilter": "Webpages",
            },
            headers={"Ocp-Apim-Subscription-Key": key},
        )
        for item in payload.get("webPages", {}).get("value", []):
            results.append(
                {
                    "provider": "bing",
                    "query": query,
                    "name": item.get("name", ""),
                    "url": item.get("url", ""),
                    "snippet": item.get("snippet", ""),
                }
            )
    return results


def _google_results(queries: list[str], max_per_query: int) -> list[dict]:
    key = os.environ["GOOGLE_SEARCH_API_KEY"]
    cse_id = os.environ["GOOGLE_CSE_ID"]
    results = []
    for query in queries:
        remaining = max_per_query
        start = 1
        while remaining > 0:
            count = min(remaining, 10)
            payload = _get_json(
                GOOGLE_ENDPOINT,
                params={
                    "key": key,
                    "cx": cse_id,
                    "q": query,
                    "num": count,
                    "start": start,
                    "safe": "active",
                },
            )
            items = payload.get("items", [])
            if not items:
                break
            for item in items:
                results.append(
                    {
                        "provider": "google",
                        "query": query,
                        "name": item.get("title", ""),
                        "url": item.get("link", ""),
                        "snippet": item.get("snippet", ""),
                    }
                )
            received = len(items)
            remaining -= received
            start += received
            if received < count:
                break
    return results


def fetch_search_results() -> str:
    """Fetch normalized search results for the configured provider."""
    provider = _provider()
    queries = _queries()
    max_per_query = _env_int("EVENT_SEARCH_RESULTS_PER_QUERY", 8)
    if provider == "bing":
        results = _bing_results(queries, max_per_query)
    else:
        results = _google_results(queries, max_per_query)
    logger.info(
        "Search discovery fetched %d results from %s across %d queries",
        len(results),
        provider,
        len(queries),
    )
    return json.dumps({"provider": provider, "results": results})


def contains_autodesk_reference(*values: str) -> bool:
    haystack = " ".join(value or "" for value in values)
    return any(pattern.search(haystack) for pattern in AUTODESK_EXCLUSION_PATTERNS)


def _canonical_url(url: str) -> str:
    parsed = urlparse(url.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return ""
    query = [
        (key, value)
        for key, value in parse_qsl(parsed.query, keep_blank_values=True)
        if not key.casefold().startswith(("utm_", "gclid", "fbclid"))
    ]
    return urlunparse(
        (
            parsed.scheme.casefold(),
            parsed.netloc.casefold(),
            parsed.path.rstrip("/") or "/",
            "",
            urlencode(query),
            "",
        )
    )


def _looks_like_event(name: str, snippet: str) -> bool:
    haystack = f"{name} {snippet}".casefold()
    return any(term in haystack for term in CONFERENCE_TERMS)


_last_verification_request: dict[str, float] = {}


def _verify_event_page(url: str) -> bool:
    """Reject pages that mention Autodesk or cannot be fetched for review."""
    if not _env_bool("EVENT_SEARCH_VERIFY_PAGES", True):
        return True
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        return False

    domain = parsed.netloc.casefold()
    last_request = _last_verification_request.get(domain, 0.0)
    wait = 1.0 - (time.time() - last_request)
    if wait > 0:
        time.sleep(wait)
    _last_verification_request[domain] = time.time()

    try:
        response = requests.get(
            url,
            headers={
                "User-Agent": os.getenv(
                    "SCRAPER_USER_AGENT",
                    "Mozilla/5.0 (compatible; EventHunter/1.0)",
                )
            },
            timeout=REQUEST_TIMEOUT,
        )
        response.raise_for_status()
        text = BeautifulSoup(response.text, "html.parser").get_text(" ", strip=True)
        if not text:
            return False
        if contains_autodesk_reference(text):
            logger.info("Rejected %s because its page mentions an Autodesk term", url)
            return False
        return True
    except Exception as exc:
        logger.info("Rejected %s because page verification failed: %s", url, exc)
        return False


def _event_id(name: str, url: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", name.casefold()).strip("_")[:56]
    digest = hashlib.sha1(url.encode("utf-8")).hexdigest()[:12]
    return f"search_conf_{slug or 'candidate'}_{digest}"


def _event_from_result(result: dict, provider: str) -> EventMeta | None:
    name = " ".join(str(result.get("name", "")).split())
    url = _canonical_url(str(result.get("url", "")))
    snippet = " ".join(str(result.get("snippet", "")).split())
    if len(name) < 5 or not url:
        return None
    if contains_autodesk_reference(name, snippet, url):
        return None
    if not _looks_like_event(name, snippet):
        return None
    if not _verify_event_page(url):
        return None

    return EventMeta(
        event_id=_event_id(name, url),
        name=name,
        dates=f"TBD {os.getenv('EVENT_SEARCH_YEAR', str(datetime.now().year)).strip()}",
        location="TBD (verify official event site)",
        focus_area="Marketing, retail, CPG, commerce, and adjacent events",
        est_attendees="Unknown",
        lineup_status="Unconfirmed",
        speaker_source_url="",
        event_url=url,
        notes=(
            f"Candidate discovered via {provider.title()} search and passed the "
            "strict exclusion and official-page verification filters."
        ),
        render=False,
    )


def scrape_events(payload: str) -> list[EventMeta]:
    """Parse, filter, verify, and deduplicate search results into event stubs."""
    decoded = json.loads(payload)
    provider = str(decoded.get("provider", "search"))
    results = decoded.get("results", [])
    if not isinstance(results, list):
        raise ValueError("Search payload results must be a list")

    max_candidates = _env_int("EVENT_SEARCH_MAX_CANDIDATES", 40)
    events = []
    seen_urls: set[str] = set()
    seen_ids: set[str] = set()
    rejected_autodesk = 0
    rejected_non_event = 0
    rejected_verification = 0

    for result in results:
        if not isinstance(result, dict):
            continue
        name = str(result.get("name", ""))
        snippet = str(result.get("snippet", ""))
        url = _canonical_url(str(result.get("url", "")))
        if contains_autodesk_reference(name, snippet, url):
            rejected_autodesk += 1
            continue
        if not _looks_like_event(name, snippet):
            rejected_non_event += 1
            continue
        if not url or url in seen_urls:
            continue
        seen_urls.add(url)
        candidate = _event_from_result(result, provider)
        if candidate is None:
            rejected_verification += 1
            continue
        if candidate.event_id in seen_ids:
            continue
        seen_ids.add(candidate.event_id)
        events.append(candidate)
        if len(events) >= max_candidates:
            break

    logger.info(
        "Search discovery retained %d candidates; rejected %d Autodesk-related, "
        "%d non-event, and %d failed verification",
        len(events),
        rejected_autodesk,
        rejected_non_event,
        rejected_verification,
    )
    return events


AGGREGATOR = AggregatorMeta(
    aggregator_id="web_search_conferences",
    name="Google/Bing Conference Discovery",
    source_url="search://google-or-bing",
    focus_area="U.S. Marketing, Retail, CPG, Commerce, Martech",
    fetch_fn=fetch_search_results,
)
