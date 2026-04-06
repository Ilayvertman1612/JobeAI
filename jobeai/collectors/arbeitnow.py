"""
Arbeitnow job board collector.

Fetches jobs from the public Arbeitnow API — no API key required.
API docs: https://www.arbeitnow.com/api/job-board-api

Arbeitnow field → RawJob mapping
----------------------------------
url          → source_url  (canonical job URL, used as dedup key)
title        → title
company_name → company
location     → location
description  → description (HTML stripped to plain text)
remote       → extra["is_remote"]  (boolean from API)
tags         → extra["tags"]  (linked to job_skills by IngestionService)
job_types    → extra["job_types"]
created_at   → posted_date (unix timestamp → datetime)
slug         → extra["slug"]
"arbeitnow"  → source
salary       → NULL (not provided by Arbeitnow)
"""

import logging
import time
from datetime import datetime, timezone
from html.parser import HTMLParser
from typing import Optional

import httpx

from jobeai.collectors.base import BaseCollector, RawJob

logger = logging.getLogger(__name__)

API_URL         = "https://www.arbeitnow.com/api/job-board-api"
DEFAULT_PAGES   = 5
REQUEST_DELAY   = 0.5   # seconds between pages (be polite to the API)
REQUEST_TIMEOUT = 15    # seconds per request


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

class _HTMLStripper(HTMLParser):
    """Minimal HTML → plain-text converter using the stdlib parser."""

    def __init__(self) -> None:
        super().__init__()
        self._parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self._parts.append(data)

    def get_text(self) -> str:
        return " ".join(self._parts).strip()


def _strip_html(text: str) -> str:
    if not text:
        return ""
    s = _HTMLStripper()
    s.feed(text)
    return s.get_text()


def _derive_country(location: str, is_remote: bool) -> str:
    """Map an Arbeitnow location string to a short country code."""
    loc = location.lower().strip()
    if not loc or loc in ("remote", "worldwide", "anywhere"):
        return "WORLDWIDE"
    if any(x in loc for x in ("usa", "united states", "new york", "san francisco",
                               "chicago", "austin", "seattle", "boston")):
        return "US"
    if any(x in loc for x in ("uk", "united kingdom", "london", "manchester",
                               "birmingham", "edinburgh", "bristol")):
        return "GB"
    if any(x in loc for x in ("germany", "deutschland", "berlin", "munich", "münchen",
                               "hamburg", "frankfurt", "cologne", "köln", "düsseldorf")):
        return "DE"
    if any(x in loc for x in ("canada", "toronto", "vancouver", "montreal")):
        return "CA"
    if any(x in loc for x in ("australia", "sydney", "melbourne", "brisbane")):
        return "AU"
    if any(x in loc for x in ("europe", "eu ", "european")):
        return "EU"
    if is_remote:
        return "WORLDWIDE"
    return location[:50]


# ---------------------------------------------------------------------------
# Collector
# ---------------------------------------------------------------------------

class ArbeitnowCollector(BaseCollector):
    """Collects jobs from the Arbeitnow public API.

    Paginates through pages of ~100 jobs each.  Stops early if a page
    returns no results or 3 consecutive pages fail.

    Args:
        pages: Number of pages to fetch.  Default is DEFAULT_PAGES (5).
               Pass a lower value in tests to keep runs fast.
    """

    def __init__(self, pages: int = DEFAULT_PAGES) -> None:
        self._pages = pages

    def collect(self, **kwargs) -> list[RawJob]:
        results: list[RawJob] = []
        consecutive_failures = 0

        for page in range(1, self._pages + 1):
            logger.info("Arbeitnow: fetching page %d", page)
            try:
                items = self._fetch_page(page)
            except Exception as exc:
                logger.warning("Arbeitnow: page %d failed — %s", page, exc)
                consecutive_failures += 1
                if consecutive_failures >= 3:
                    logger.warning(
                        "Arbeitnow: 3 consecutive failures, stopping pagination"
                    )
                    break
                continue

            if not items:
                logger.info("Arbeitnow: page %d returned 0 results, stopping early", page)
                break

            consecutive_failures = 0
            page_jobs = [self._map(item) for item in items]
            page_jobs = [j for j in page_jobs if j is not None]
            results.extend(page_jobs)
            logger.info("Arbeitnow: page %d → %d jobs (total so far: %d)",
                        page, len(page_jobs), len(results))

            if page < self._pages:
                time.sleep(REQUEST_DELAY)

        logger.info("Arbeitnow: completed — collected %d jobs total", len(results))
        return results

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _fetch_page(self, page: int) -> list[dict]:
        r = httpx.get(
            API_URL,
            params={"page": page},
            timeout=REQUEST_TIMEOUT,
            follow_redirects=True,
        )
        r.raise_for_status()
        return r.json().get("data", [])

    @staticmethod
    def _map(item: dict) -> Optional[RawJob]:
        source_url = (item.get("url") or "").strip()
        if not source_url:
            return None

        title = (item.get("title") or "").strip()
        if not title:
            return None

        is_remote = bool(item.get("remote", False))
        location  = (item.get("location") or "").strip()

        posted_date: Optional[datetime] = None
        created_at = item.get("created_at")
        if created_at:
            try:
                posted_date = datetime.fromtimestamp(int(created_at), tz=timezone.utc)
            except (ValueError, OSError, OverflowError):
                pass

        return RawJob(
            title       = title,
            source      = "arbeitnow",
            source_url  = source_url,
            company     = (item.get("company_name") or "Unknown").strip(),
            country     = _derive_country(location, is_remote),
            location    = location,
            description = _strip_html(item.get("description") or ""),
            salary_min  = None,
            salary_max  = None,
            posted_date = posted_date,
            extra       = {
                "slug":      (item.get("slug") or ""),
                "tags":      [t for t in (item.get("tags") or []) if isinstance(t, str)],
                "job_types": item.get("job_types") or [],
                "is_remote": is_remote,
            },
        )
