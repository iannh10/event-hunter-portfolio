"""
Fetch layer. Handles both static pages (fast, via requests) and JS-rendered
pages (via Playwright) behind one interface, with polite rate limiting and
basic retry. Returns rendered HTML text either way.
"""
import os
import time
import hashlib
import logging

import requests

logger = logging.getLogger("scraper.fetcher")

_DEFAULT_UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
USER_AGENT = os.environ.get("SCRAPER_USER_AGENT", _DEFAULT_UA)
DEFAULT_DELAY_SECONDS = 2.0  # politeness delay between requests to the SAME domain
REQUEST_TIMEOUT = 20


class FetchError(Exception):
    pass


def fetch_static(url: str) -> str:
    """Plain HTTP GET for sites that render server-side HTML."""
    headers = {"User-Agent": USER_AGENT}
    resp = requests.get(url, headers=headers, timeout=REQUEST_TIMEOUT)
    resp.raise_for_status()
    return resp.text


def fetch_rendered(url: str, wait_selector: str | None = None, wait_ms: int = 5000) -> str:
    """
    JS-rendered fetch via Playwright, for pages whose speaker grids load
    client-side. Imported lazily so static-only runs don't need a browser
    installed.
    """
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(user_agent=USER_AGENT)
        try:
            page.goto(url, timeout=REQUEST_TIMEOUT * 1000, wait_until="load")
            if wait_selector:
                page.wait_for_selector(wait_selector, timeout=wait_ms)
            else:
                page.wait_for_timeout(wait_ms)
            html = page.content()
        finally:
            browser.close()
    return html


def fetch(url: str, render: bool = False, wait_selector: str | None = None, retries: int = 2) -> str:
    """
    Single entry point adapters should call. Set render=True for JS-heavy
    pages. Retries once on failure with backoff before giving up.
    """
    last_err = None
    for attempt in range(retries + 1):
        try:
            if render:
                return fetch_rendered(url, wait_selector=wait_selector)
            return fetch_static(url)
        except Exception as e:
            last_err = e
            logger.warning(f"Fetch attempt {attempt + 1} failed for {url}: {e}")
            if attempt < retries:
                time.sleep(3 * (attempt + 1))
    raise FetchError(f"Failed to fetch {url} after {retries + 1} attempts: {last_err}")


def content_hash(html: str) -> str:
    """Cheap fingerprint for change detection at the whole-page level."""
    return hashlib.sha256(html.encode("utf-8", errors="ignore")).hexdigest()


_last_request_time: dict[str, float] = {}


def polite_delay(domain: str, delay: float = DEFAULT_DELAY_SECONDS):
    """Call before each fetch to a given domain to avoid hammering any one site."""
    last = _last_request_time.get(domain, 0)
    elapsed = time.time() - last
    if elapsed < delay:
        time.sleep(delay - elapsed)
    _last_request_time[domain] = time.time()
