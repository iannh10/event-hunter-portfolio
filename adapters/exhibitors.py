"""Parsers for public company/exhibitor directories.

These records are intentionally separate from speaker records. Trade-show
directories identify companies, booths, categories, and public profile links;
they do not identify people who belong in the speaker-lead pipeline.
"""
from urllib.parse import urljoin

from bs4 import BeautifulSoup


def empty_exhibitor(name: str) -> dict:
    return {
        "name": name,
        "category": None,
        "booth": None,
        "profile_url": None,
        "website_url": None,
        "description": None,
    }


def _text(element):
    return " ".join(element.get_text(" ", strip=True).split()) if element else None


def scrape_supplyside(html: str, _source_url: str = "") -> list[dict]:
    """Parse the public A2Z exhibitor table used by SupplySide Global."""
    base_url = "https://exhibitor.supplysideglobal.com/supplysideglobal26/Public/Exhibitors.aspx"
    exhibitors = []
    seen = set()
    soup = BeautifulSoup(html, "html.parser")
    for link in soup.select("a.exhibitorName"):
        name = _text(link)
        if not name or name.casefold() in seen:
            continue
        row = link.find_parent("tr")
        booth = _text(row.select_one("a.boothLabel")) if row else None
        item = empty_exhibitor(name)
        item.update({
            "booth": booth,
            "profile_url": urljoin(base_url, link.get("href", "")),
        })
        exhibitors.append(item)
        seen.add(name.casefold())
    return exhibitors


def scrape_cosmoprof(html: str, _source_url: str = "") -> list[dict]:
    """Parse public Cosmoprof rendered exhibitor cards."""
    base_url = "https://lasvegas-directory.cosmoprofnorthamerica.com/"
    exhibitors = []
    seen = set()
    soup = BeautifulSoup(html, "html.parser")
    for link in soup.select("a[href^='/exhibitor/']"):
        name = _text(link)
        if not name or name.casefold() in seen:
            continue
        card = link.find_parent("div", class_=lambda value: value and "sponsor-card" in value)
        category = _text(card.select_one("[data-styleid='product-company']")) if card else None
        booth = None
        if card:
            hall = _text(card.select_one("[data-styleid='cardHall']"))
            stand = _text(card.select_one("[data-styleid='cardStand']"))
            booth = " ".join(part for part in (hall, stand) if part)
        item = empty_exhibitor(name)
        item.update({
            "category": category,
            "booth": booth,
            "profile_url": urljoin(base_url, link.get("href", "")),
        })
        exhibitors.append(item)
        seen.add(name.casefold())
    return exhibitors


def scrape_packexpo(html: str, source_url: str = "") -> list[dict]:
    """Parse the rendered MapYourShow exhibitor option directory.

    MapYourShow exposes the full public company list as options in
    ``#floorplan-search-value-select``. The option value is the stable
    exhibitor ID; booth details load only after a company is selected, so the
    base directory URL is retained as the public profile reference.
    """
    exhibitors = []
    seen = set()
    soup = BeautifulSoup(html, "html.parser")
    for option in soup.select("#floorplan-search-value-select option[value]"):
        exhibitor_id = option.get("value", "").strip()
        name = _text(option)
        if not exhibitor_id or not name or name.casefold() in seen:
            continue
        item = empty_exhibitor(name)
        item["profile_url"] = f"{source_url}?exhid={exhibitor_id}"
        exhibitors.append(item)
        seen.add(name.casefold())
    return exhibitors
