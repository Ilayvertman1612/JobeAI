"""
Himalayas job board collector.

Fetches structured remote jobs from the Himalayas public API — no API key.
API: https://himalayas.app/jobs/api?limit=20&offset=0

Himalayas field → RawJob mapping
----------------------------------
title                → title
companyName          → company
locationRestrictions → location  (array joined as ", "; [] = "Worldwide")
minSalary            → salary_min
maxSalary            → salary_max
seniority            → seniority  (mapped to canonical labels)
categories           → role_category (first matched category)
applicationUrl       → source_url
description          → description  (HTML stripped)
"""

import logging
import time
from html.parser import HTMLParser
from typing import Optional

import httpx

from jobeai.collectors.base import BaseCollector, RawJob

logger = logging.getLogger(__name__)

API_URL      = "https://himalayas.app/jobs/api"
PAGE_SIZE    = 20
REQUEST_DELAY = 0.5   # seconds between pages
MAX_JOBS     = 500    # safety cap
TIMEOUT      = 20

_SENIORITY_MAP: dict[str, str] = {
    "entry-level": "junior",
    "entry level": "junior",
    "intern":      "junior",
    "junior":      "junior",
    "mid-level":   "mid",
    "mid level":   "mid",
    "mid":         "mid",
    "senior":      "senior",
    "lead":        "lead",
    "manager":     "staff",
    "staff":       "staff",
    "principal":   "staff",
    "director":    "director",
    "vp":          "director",
    "executive":   "director",
}

# parentCategories values → role_category
_PARENT_CAT_MAP: dict[str, str] = {
    "developer":      "software_engineering",
    "devops":         "devops",
    "design":         "design",
    "product":        "product",
    "data":           "data",
    "marketing":      "other",
    "sales":          "other",
    "human resources": "other",
    "finance":        "other",
    "legal":          "other",
    "support":        "other",
    "operations":     "other",
}

# category slug keywords → role_category (checked via substring)
_SLUG_KEYWORDS: list[tuple[str, str]] = [
    ("data-science",       "data"),
    ("machine-learning",   "data"),
    ("data-engineering",   "data"),
    ("data-analyst",       "data"),
    ("ml-engineer",        "data"),
    ("devops",             "devops"),
    ("sre",                "devops"),
    ("infrastructure",     "devops"),
    ("cloud-engineer",     "devops"),
    ("platform-engineer",  "devops"),
    ("ux-",                "design"),
    ("ui-",                "design"),
    ("product-design",     "design"),
    ("product-manager",    "product"),
    ("product-owner",      "product"),
    ("software-engineering", "software_engineering"),
    ("frontend-",          "software_engineering"),
    ("backend-",           "software_engineering"),
    ("full-stack",         "software_engineering"),
    ("mobile-",            "software_engineering"),
    ("ios-",               "software_engineering"),
    ("android-",           "software_engineering"),
]


class _HTMLStripper(HTMLParser):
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
    s.feed(str(text))
    return s.get_text()[:5000]


def _map_seniority(raw) -> Optional[str]:
    """Handle both string and list seniority values from the API."""
    if isinstance(raw, list):
        raw = raw[0] if raw else ""
    if not raw:
        return None
    return _SENIORITY_MAP.get(str(raw).lower().strip())


def _map_category(parent_categories: list, slug_categories: list) -> Optional[str]:
    """Derive role_category from parentCategories (primary) or slug keywords."""
    for pc in (parent_categories or []):
        mapped = _PARENT_CAT_MAP.get(str(pc).lower().strip())
        if mapped:
            return mapped

    combined = " ".join(str(c).lower() for c in (slug_categories or []))
    for keyword, role_cat in _SLUG_KEYWORDS:
        if keyword in combined:
            return role_cat

    return None


class HimalayasCollector(BaseCollector):
    """Collects remote jobs from the Himalayas public API.

    Paginates through all available jobs (limit=20, offset=0+).
    Stops when total_count is reached or MAX_JOBS safety cap is hit.
    """

    def collect(self, **kwargs) -> list[RawJob]:
        results: list[RawJob] = []
        offset = 0
        total_count: Optional[int] = None

        while True:
            if total_count is not None and offset >= min(total_count, MAX_JOBS):
                break

            try:
                r = httpx.get(
                    API_URL,
                    params={"limit": PAGE_SIZE, "offset": offset},
                    timeout=TIMEOUT,
                    headers={"User-Agent": "JobeAI/1.0"},
                )
                r.raise_for_status()
                data = r.json()
            except Exception as exc:
                logger.error("Himalayas: fetch error at offset=%d — %s", offset, exc)
                break

            if total_count is None:
                total_count = data.get("totalCount") or data.get("total") or 0
                logger.info("Himalayas: %d total jobs available", total_count)

            page_jobs = data.get("jobs") or []
            if not page_jobs:
                break

            for item in page_jobs:
                job = self._map(item)
                if job:
                    results.append(job)

            offset += PAGE_SIZE

            if len(results) % 100 == 0 and len(results) > 0:
                logger.info("Himalayas: collected %d jobs so far", len(results))

            if offset < min(total_count or offset + 1, MAX_JOBS):
                time.sleep(REQUEST_DELAY)

        logger.info("Himalayas: collected %d jobs total", len(results))
        return results

    @staticmethod
    def _map(item: dict) -> Optional[RawJob]:
        # Use applicationLink (actual field name) or guid as fallback
        source_url = (
            item.get("applicationLink") or item.get("guid") or ""
        ).strip()
        if not source_url:
            return None

        title = (item.get("title") or "").strip()
        if not title:
            return None

        # Location: locationRestrictions is a list of country/region strings
        restrictions = item.get("locationRestrictions") or []
        if isinstance(restrictions, list) and restrictions:
            location = ", ".join(str(r) for r in restrictions)[:255]
        else:
            location = "Worldwide"

        # Salary
        salary_min: Optional[float] = None
        salary_max: Optional[float] = None
        for raw_val, attr in ((item.get("minSalary"), "min"), (item.get("maxSalary"), "max")):
            if raw_val is not None:
                try:
                    val = float(raw_val)
                    if val > 0:
                        if attr == "min":
                            salary_min = val
                        else:
                            salary_max = val
                except (ValueError, TypeError):
                    pass

        # pubDate is a unix timestamp
        from datetime import datetime, timezone
        posted_date = None
        pub_date = item.get("pubDate")
        if pub_date:
            try:
                posted_date = datetime.fromtimestamp(int(pub_date), tz=timezone.utc)
            except (ValueError, OSError, OverflowError):
                pass

        parent_cats = item.get("parentCategories") or []
        slug_cats   = item.get("categories") or []
        role_cat    = _map_category(parent_cats, slug_cats)

        seniority_raw = item.get("seniority")
        mapped_seniority = _map_seniority(seniority_raw)

        return RawJob(
            title         = title,
            source        = "himalayas",
            source_url    = source_url,
            company       = (item.get("companyName") or "Unknown").strip() or "Unknown",
            country       = "WORLDWIDE",
            location      = location,
            description   = _strip_html(item.get("description") or ""),
            salary_min    = salary_min,
            salary_max    = salary_max,
            posted_date   = posted_date,
            role_category = role_cat,
            extra         = {
                "is_remote":       True,
                "seniority_label": mapped_seniority,
                "tags":            [],
            },
        )
