"""
The Muse API collector.

Fetches tech/engineering jobs from The Muse public API.
No API key required for basic access — optional key raises rate limits.

API: https://www.themuse.com/api/public/jobs
Docs: https://www.themuse.com/developers/api/v2

The Muse is US-focused, culture-forward companies (Slack, HubSpot, Twilio, etc.)
with rich job descriptions — complementary to Adzuna's breadth.

Muse field → RawJob mapping
------------------------------
refs.landing_page   → source_url  (stable canonical URL, good dedup key)
name                → title
company.name        → company
locations[0].name   → location    (country derived from this)
contents (HTML)     → description (stripped to plain text)
levels[0]           → extra.levels (seniority hint, used by normalizer)
publication_date    → posted_date
categories, id      → extra
"""

import logging
from datetime import datetime
from html.parser import HTMLParser
from typing import Optional

import httpx

from jobeai.collectors.base import BaseCollector, RawJob

logger = logging.getLogger(__name__)

BASE_URL = "https://www.themuse.com/api/public/jobs"
PAGE_SIZE = 20   # Muse returns exactly 20 per page

# Tech/data categories to fetch — keeps requests focused and relevant
DEFAULT_CATEGORIES = [
    "Software Engineer",
    "Data Science",
    "DevOps / SysAdmin",
    "Machine Learning",
    "IT",
]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

class _HTMLStripper(HTMLParser):
    """Minimal HTML → plain-text converter (same pattern as RemotiveCollector)."""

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


def _derive_country(locations: list[dict]) -> str:
    """Map Muse location objects to a short country code.

    The Muse is almost entirely US companies.  Remote/flexible postings are
    WORLDWIDE, not US — classifying them as US inflates US job counts.
    """
    if not locations:
        return "US"
    name = locations[0].get("name", "").lower()
    if any(x in name for x in ("remote", "flexible", "anywhere", "worldwide")):
        return "WORLDWIDE"
    if any(x in name for x in ("london", "united kingdom", " uk", "england")):
        return "GB"
    if "canada" in name:
        return "CA"
    if "australia" in name:
        return "AU"
    return "US"


# ---------------------------------------------------------------------------
# Collector
# ---------------------------------------------------------------------------

class TheMuseCollector(BaseCollector):
    """Collects tech jobs from The Muse public API.

    Fetches multiple category pages so the result set stays focused on
    engineering and data roles.

    Args:
        api_key: Optional Muse API key for higher rate limits.
                 Register for free at https://www.themuse.com/developers
        pages_per_category: Pages to fetch per category (default 5 → ~100 jobs).
        categories: Muse category names to query.  Defaults to tech-focused set.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        pages_per_category: int = 5,
        categories: Optional[list[str]] = None,
    ) -> None:
        self._api_key  = api_key or ""
        self._pages    = pages_per_category
        self._categories = categories or DEFAULT_CATEGORIES

    def collect(self, **kwargs) -> list[RawJob]:
        results: list[RawJob] = []
        for category in self._categories:
            jobs = self._fetch_category(category)
            results.extend(jobs)
            logger.info("The Muse [%s]: collected %d jobs", category, len(jobs))
        return results

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _fetch_category(self, category: str) -> list[RawJob]:
        jobs: list[RawJob] = []
        for page in range(self._pages):
            items = self._fetch_page(category, page)
            if not items:
                break  # No more results for this category
            for item in items:
                job = self._map(item)
                if job:
                    jobs.append(job)
        return jobs

    def _fetch_page(self, category: str, page: int) -> list[dict]:
        params: dict = {
            "category":   category,
            "page":       page,
            "descending": "true",
        }
        if self._api_key:
            params["api_key"] = self._api_key

        try:
            r = httpx.get(BASE_URL, params=params, timeout=20)
            r.raise_for_status()
            return r.json().get("results", [])
        except httpx.HTTPStatusError as e:
            logger.warning(
                "The Muse HTTP %s — page %d / category '%s': %s",
                e.response.status_code, page, category, e,
            )
            return []
        except Exception as e:
            logger.warning(
                "The Muse fetch error — page %d / category '%s': %s",
                page, category, e,
            )
            return []

    @staticmethod
    def _map(item: dict) -> Optional[RawJob]:
        source_url = (item.get("refs") or {}).get("landing_page", "").strip()
        if not source_url:
            return None

        title = item.get("name", "").strip()
        if not title:
            return None

        company   = (item.get("company") or {}).get("name", "Unknown").strip()
        locations = item.get("locations") or []
        location  = locations[0].get("name", "") if locations else ""
        country   = _derive_country(locations)

        contents    = item.get("contents") or ""
        description = _strip_html(contents)

        posted_date: Optional[datetime] = None
        pub_str = item.get("publication_date") or ""
        if pub_str:
            try:
                posted_date = datetime.fromisoformat(pub_str.replace("Z", "+00:00"))
            except ValueError:
                pass

        categories = [c.get("name", "") for c in (item.get("categories") or [])]
        levels     = [(l.get("short_name") or "") for l in (item.get("levels") or [])]

        return RawJob(
            title       = title,
            source      = "themuse",
            source_url  = source_url,
            company     = company,
            country     = country,
            location    = location,
            description = description,
            posted_date = posted_date,
            salary_min  = None,   # The Muse does not publish salary
            salary_max  = None,
            extra       = {
                "muse_id":    item.get("id"),
                "categories": categories,
                "levels":     levels,
            },
        )
