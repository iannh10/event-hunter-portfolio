"""Shared event quality rules used at ingestion and export boundaries."""

from __future__ import annotations

import re
from datetime import date, datetime, timezone

from date_utils import parse_event_date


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


def is_us_location(value: str | None) -> bool:
    """Return whether a location is an identifiable U.S. or U.S.-hosted event."""

    normalized = " ".join(str(value or "").split())
    if re.search(r"\b(?:United States|U\.?S\.?A?\.?|USA|US)\b", normalized, re.IGNORECASE):
        return True
    state_pattern = "|".join(sorted(US_STATE_NAMES, key=len, reverse=True))
    abbreviation_pattern = "|".join(sorted(US_STATE_ABBREVIATIONS))
    return bool(
        re.search(rf",\s*(?:{state_pattern})\b", normalized)
        or re.search(rf",\s*(?:{abbreviation_pattern})\b", normalized)
    )


def validate_event_metadata(event: dict, *, require_future: bool = False) -> list[str]:
    """Return human-readable quality failures for an event record."""

    errors: list[str] = []
    if not str(event.get("name") or "").strip():
        errors.append("missing event name")

    parsed_date = parse_event_date(event.get("dates"))
    if parsed_date is None:
        errors.append("no parseable event date")
    elif require_future and parsed_date.date() < datetime.now(timezone.utc).date():
        errors.append(f"event date is in the past: {parsed_date.date().isoformat()}")

    location = str(event.get("location") or "").strip()
    if not location:
        errors.append("missing event location")
    elif not is_us_location(location):
        errors.append(f"non-U.S. location: {location}")

    if str(event.get("region") or "US").upper() != "US":
        errors.append(f"non-U.S. region: {event.get('region')}")
    return errors
