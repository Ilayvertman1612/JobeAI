"""
The Muse API collector.

Fetches tech/engineering jobs from The Muse public API.
API key is optional — anonymous access works but rate limits are tighter.

API: https://www.themuse.com/api/public/jobs
Docs: https://www.themuse.com/developers/api/v2

The Muse is US-focused with culture-forward companies (Slack, HubSpot, Twilio, etc.)
and rich job descriptions — complementary to Adzuna's breadth.

Muse field → RawJob mapping
------------------------------
refs.landing_page   → source_url  (stable canonical URL, dedup key)
name                → title
company.name        → company
locations[*].name   → location    (joined with ", " when multiple)
levels[0].name      → seniority   (mapped via _LEVEL_MAP)
categories[0].name  → role_category (mapped via _CATEGORY_MAP)
contents (HTML)     → description (stripped to plain text)
publication_date    → posted_date
id, categories,
levels              → extra
"""

import logging
import time
from datetime import datetime
from html.parser import HTMLParser
from typing import Optional

import httpx

from jobeai.collectors.base import BaseCollector, RawJob

logger = logging.getLogger(__name__)

BASE_URL      = "https://www.themuse.com/api/public/jobs"
PAGE_SIZE     = 20    # Muse returns exactly 20 per page
REQUEST_DELAY = 1.0   # seconds between page requests — be polite

# Tech/data categories to fetch — keeps requests focused on relevant roles
DEFAULT_CATEGORIES = [
    "Software Engineer",
    "Data Science",
    "DevOps / SysAdmin",
    "Machine Learning",
    "IT",
]

# Muse levels[0].name → normalised seniority
_LEVEL_MAP: dict[str, str] = {
    "Entry Level":   "junior",
    "Mid Level":     "mid",
    "Senior Level":  "senior",
    "Manager":       "staff",
    "Director":      "staff",
    "VP":            "principal",
}

# Muse categories[0].name → role_category
_CATEGORY_MAP: dict[str, str] = {
    "Software Engineer":  "software_engineering",
    "Data Science":       "data",
    "DevOps / SysAdmin":  "devops",
    "DevOps":             "devops",
    "Machine Learning":   "ai_ml",
    "Design":             "design",
    "Product":            "product",
    "Marketing":          "other",
    "IT":                 "software_engineering",
}


# ── Helpers ───────────────────────────────────────────────────────────────────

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
    classified WORLDWIDE rather than US to avoid inflating US job counts.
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


# ── Collector ─────────────────────────────────────────────────────────────────

class TheMuseCollector(BaseCollector):
    """Collects tech jobs from The Muse public API.

    Fetches multiple category pages so the result set stays focused on
    engineering and data roles.  Deduplicates within the run by source_url.

    Args:
        api_key:            Optional Muse API key for higher rate limits.
                            Register for free at https://www.themuse.com/developers
        pages_per_category: Pages to fetch per category (default 5 → ~100 jobs).
        categories:         Muse category names to query.
                            Defaults to DEFAULT_CATEGORIES (tech-focused set).
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        pages_per_category: int = 5,
        categories: Optional[list[str]] = None,
    ) -> None:
        self._api_key    = api_key or ""
        self._pages      = pages_per_category
        self._categories = categories or DEFAULT_CATEGORIES

    def collect(self, **kwargs) -> list[RawJob]:
        seen_urls: set[str] = set()
        results:   list[RawJob] = []

        for cat_idx, category in enumerate(self._categories):
            jobs = self._fetch_category(category, seen_urls)
            results.extend(jobs)
            logger.info("The Muse [%s]: %d jobs (total so far: %d)",
                        category, len(jobs), len(results))
            # Small inter-category gap on top of per-page delay
            if cat_idx < len(self._categories) - 1:
                time.sleep(REQUEST_DELAY)

        logger.info("The Muse: collected %d jobs total across %d categories",
                    len(results), len(self._categories))
        return results

    # ── Internal ──────────────────────────────────────────────────────────────

    def _fetch_category(self, category: str, seen_urls: set[str]) -> list[RawJob]:
        jobs: list[RawJob] = []
        for page in range(self._pages):
            if page > 0:
                time.sleep(REQUEST_DELAY)   # 1 s between page requests
            items = self._fetch_page(category, page)
            if not items:
                break                        # no more results for this category
            for item in items:
                job = self._map(item)
                if job and job.source_url not in seen_urls:
                    seen_urls.add(job.source_url)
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

        title = (item.get("name") or "").strip()
        if not title:
            return None

        company   = ((item.get("company") or {}).get("name") or "Unknown").strip()
        locations = item.get("locations") or []

        # Join all location names (multiple cities are common on The Muse)
        location = ", ".join(
            loc.get("name", "") for loc in locations if loc.get("name")
        )
        country  = _derive_country(locations)

        description = _strip_html(item.get("contents") or "")

        posted_date: Optional[datetime] = None
        pub_str = item.get("publication_date") or ""
        if pub_str:
            try:
                posted_date = datetime.fromisoformat(pub_str.replace("Z", "+00:00"))
            except ValueError:
                pass

        # ── Seniority: map levels[0].name via _LEVEL_MAP ──────────────────────
        levels_raw = item.get("levels") or []
        level_name = (levels_raw[0].get("name") or "") if levels_raw else ""
        seniority  = _LEVEL_MAP.get(level_name, "mid") if level_name else None

        # ── Role category: map categories[0].name via _CATEGORY_MAP ──────────
        categories_raw = item.get("categories") or []
        cat_name       = (categories_raw[0].get("name") or "") if categories_raw else ""
        role_category  = _CATEGORY_MAP.get(cat_name, "other") if cat_name else None

        return RawJob(
            title         = title,
            source        = "themuse",
            source_url    = source_url,
            company       = company,
            country       = country,
            location      = location,
            description   = description,
            salary_min    = None,   # The Muse does not publish salary data
            salary_max    = None,
            posted_date   = posted_date,
            seniority     = seniority,
            role_category = role_category,
            extra         = {
                "muse_id":    item.get("id"),
                "categories": [c.get("name", "") for c in categories_raw],
                "levels":     [l.get("name", "") for l in levels_raw],
            },
        )
