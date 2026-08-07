"""Shared date parsing for the scraper, dashboard, and workbook export.

Event sources publish dates in several human-readable forms.  The rest of the
application should not each implement a slightly different parser.
"""

from __future__ import annotations

import re
from datetime import datetime


MONTH_PATTERN = (
    r"January|February|March|April|May|June|July|August|September|October|"
    r"November|December|Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec"
)
MONTHS = {
    name.casefold(): index
    for index, name in enumerate(
        (
            "January", "February", "March", "April", "May", "June",
            "July", "August", "September", "October", "November", "December",
        ),
        start=1,
    )
}
MONTH_ALIASES = {name[:3].casefold(): number for name, number in MONTHS.items()}

ISO_DATE_PATTERN = re.compile(r"\b20\d{2}-\d{2}-\d{2}\b")
NUMERIC_DATE_PATTERN = re.compile(r"\b\d{1,2}[/-]\d{1,2}[/-]20\d{2}\b")
DATE_PATTERN = re.compile(
    rf"\b(?P<month>{MONTH_PATTERN})\s+(?P<day>\d{{1,2}})"
    rf"(?:\s*(?:[-–+&]|through|to)\s*(?:{MONTH_PATTERN}\s+)?\d{{1,2}})?"
    rf"[,\s]+(?P<year>20\d{{2}})\b",
    re.IGNORECASE,
)
MONTH_YEAR_PATTERN = re.compile(
    rf"\b(?P<month>{MONTH_PATTERN})\s+(?P<year>20\d{{2}})\b",
    re.IGNORECASE,
)


def _month_number(value: str) -> int:
    normalized = value.casefold()
    return MONTHS.get(normalized) or MONTH_ALIASES[normalized[:3]]


def parse_event_date(value: str | None) -> datetime | None:
    """Return the first concrete date in *value*, or ``None`` on failure."""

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
