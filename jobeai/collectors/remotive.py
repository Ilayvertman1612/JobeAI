"""
Remotive API collector.

Fetches remote-only jobs from remotive.com/api/remote-jobs and maps them
to RawJob objects.  No API key required — the endpoint is public.

Remotive field → RawJob mapping
--------------------------------
url                          → source_url
title                        → title
company_name                 → company
candidate_required_location  → location  (country is derived from this)
description (HTML)           → description (stripped to plain text)
salary (free text)           → salary_min, salary_max (parsed)
publication_date             → posted_date
category, tags, job_type, id → extra
"""

import logging
import re
import time
from datetime import datetime
from html.parser import HTMLParser
from typing import Optional

import httpx

from jobeai.collectors.base import BaseCollector, RawJob

logger = logging.getLogger(__name__)

API_URL = "https://remotive.com/api/remote-jobs"

# Category slug → role_category
_CATEGORY_ROLE_MAP: dict[str, str] = {
    "Software Development": "software_engineering",
    "Data Science":         "data",
    "DevOps / Sysadmin":    "devops",
    "Product":              "product",
    "Design":               "design",
}

# Default categories fetched in multi-category mode
DEFAULT_CATEGORIES: list[str] = [
    "software-dev",
    "data",
    "devops-sysadmin",
    "product",
    "design",
    "finance-legal",
]

# Matches a number (with optional commas/decimals) optionally followed by K/k
_SALARY_RE = re.compile(r"([\d,]+(?:\.\d+)?)\s*([kK]?)")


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
    s = _HTMLStripper()
    s.feed(text)
    return s.get_text()


def _parse_salary(text: str) -> tuple[Optional[float], Optional[float]]:
    """Extract (min, max) salary from a free-text string.

    Handles: "$80,000 - $100,000", "$50K", "100000", "$40/hr", etc.
    Returns (None, None) when unparseable or empty.
    """
    if not text:
        return None, None

    values: list[float] = []
    for num_str, suffix in _SALARY_RE.findall(text):
        num_str = num_str.replace(",", "")
        if not num_str:
            continue
        v = float(num_str)
        if suffix:
            v *= 1000
        values.append(v)

    if not values:
        return None, None
    if len(values) >= 2:
        lo, hi = sorted(values[:2])
        return lo, hi
    return values[0], None


def _derive_country(location: str) -> str:
    """Map a Remotive location string to a short country code.

    Remotive locations are free text like "USA Only", "Worldwide",
    "Brazil, Argentina", "Europe", etc.
    """
    loc = location.lower().strip()

    if not loc or loc in ("worldwide", "anywhere", "remote", ""):
        return "WORLDWIDE"
    if any(x in loc for x in ("usa", "united states", "us only", "u.s.", "america")):
        return "US"
    if any(x in loc for x in ("uk", "united kingdom", "great britain", "england")):
        return "GB"
    if "canada" in loc:
        return "CA"
    if "australia" in loc:
        return "AU"
    if "germany" in loc:
        return "DE"
    if "europe" in loc:
        return "EU"
    if "latin america" in loc or "latam" in loc:
        return "LATAM"

    # For multi-country strings, store the raw value (capped at 50 chars)
    return location[:50]


# ---------------------------------------------------------------------------
# Collector
# ---------------------------------------------------------------------------

class RemotiveCollector(BaseCollector):
    """Collects remote jobs from the Remotive public API.

    The API is unauthenticated.  Two modes:
    - Single category: pass category="software-dev" (legacy behaviour)
    - Multi-category:  pass categories=["software-dev", "data", ...] to
      fetch several slugs with a 2-second delay between requests.
      Defaults to DEFAULT_CATEGORIES when categories=[] is not overridden.

    Args:
        category:   Single Remotive category slug (legacy / pipeline --source).
        categories: List of category slugs for multi-category mode.
                    Pass None to keep single-category behaviour.
    """

    def __init__(
        self,
        category: Optional[str] = None,
        categories: Optional[list[str]] = None,
    ) -> None:
        self._category   = category
        self._categories = categories

    def collect(self, **kwargs) -> list[RawJob]:
        if self._categories is not None:
            return self._collect_multi()
        raw_items = self._fetch(self._category)
        results = [self._map(item) for item in raw_items]
        results = [r for r in results if r is not None]
        logger.info("Remotive: collected %d jobs (category=%s)",
                    len(results), self._category or "all")
        return results

    def _collect_multi(self) -> list[RawJob]:
        seen_urls: set[str] = set()
        results: list[RawJob] = []

        for i, cat in enumerate(self._categories or DEFAULT_CATEGORIES):
            raw_items = self._fetch(cat)
            page_jobs = [self._map(item) for item in raw_items]
            for job in page_jobs:
                if job and job.source_url not in seen_urls:
                    seen_urls.add(job.source_url)
                    results.append(job)
            logger.info("Remotive [%s]: %d jobs (total so far: %d)",
                        cat, len([j for j in page_jobs if j]), len(results))
            if i < len(self._categories or DEFAULT_CATEGORIES) - 1:
                time.sleep(2)

        logger.info("Remotive: multi-category total %d jobs", len(results))
        return results

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _fetch(self, category: Optional[str] = None) -> list[dict]:
        params: dict = {}
        if category:
            params["category"] = category

        try:
            r = httpx.get(API_URL, params=params, timeout=20)
            r.raise_for_status()
            return r.json().get("jobs", [])
        except httpx.HTTPStatusError as e:
            logger.error("Remotive HTTP %s: %s", e.response.status_code, e)
            return []
        except Exception as e:
            logger.error("Remotive fetch error: %s", e)
            return []

    @staticmethod
    def _map(item: dict) -> Optional[RawJob]:
        source_url = item.get("url", "").strip()
        if not source_url:
            return None

        location = item.get("candidate_required_location", "").strip()
        salary_min, salary_max = _parse_salary(item.get("salary") or "")

        posted_date: Optional[datetime] = None
        pub_str = item.get("publication_date", "")
        if pub_str:
            try:
                posted_date = datetime.fromisoformat(pub_str.replace("Z", "+00:00"))
            except ValueError:
                pass

        category_str = item.get("category") or ""
        role_cat = _CATEGORY_ROLE_MAP.get(category_str)

        return RawJob(
            title         = item.get("title", "").strip(),
            source        = "remotive",
            source_url    = source_url,
            company       = (item.get("company_name") or "Unknown").strip(),
            country       = _derive_country(location),
            location      = location,
            description   = _strip_html(item.get("description") or ""),
            salary_min    = salary_min,
            salary_max    = salary_max,
            posted_date   = posted_date,
            role_category = role_cat,
            extra         = {
                "category":    category_str,
                "tags":        item.get("tags", []),
                "job_type":    item.get("job_type", ""),
                "remotive_id": item.get("id"),
                "logo":        item.get("company_logo", ""),
                "is_remote":   True,
            },
        )
