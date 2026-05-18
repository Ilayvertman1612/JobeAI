"""
Wellfound (AngelList Talent) collector.

Scrapes structured JobPosting JSON-LD data from Wellfound role pages.
No API key required — uses public web pages.

Strategy: fetch role listing pages and extract JSON-LD structured data.
"""

import json
import logging
import re
import time
from datetime import datetime
from typing import Optional

import httpx

from jobeai.collectors.base import BaseCollector, RawJob

logger = logging.getLogger(__name__)

BASE_URL = "https://wellfound.com"
TIMEOUT  = 20
DELAY    = 2.0  # Generous delay — we're scraping

# Role slugs to query
ROLE_SLUGS = [
    "software-engineer",
    "backend-engineer",
    "frontend-engineer",
    "full-stack-engineer",
    "data-scientist",
    "data-engineer",
    "machine-learning-engineer",
    "devops-engineer",
    "product-manager",
    "mobile-engineer",
]


def _extract_json_ld(html: str) -> list[dict]:
    """Extract all JSON-LD blocks from page HTML."""
    results: list[dict] = []
    pattern = re.compile(
        r'<script\s+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
        re.DOTALL,
    )
    for match in pattern.finditer(html):
        try:
            data = json.loads(match.group(1))
            if isinstance(data, list):
                results.extend(data)
            elif isinstance(data, dict):
                results.append(data)
        except json.JSONDecodeError:
            continue
    return results


def _safe_get(obj: object, *keys: str) -> object:
    """Safely navigate nested dicts."""
    current = obj
    for key in keys:
        if isinstance(current, dict):
            current = current.get(key)
        else:
            return None
    return current


class WellfoundCollector(BaseCollector):
    """Collects startup jobs from Wellfound via JSON-LD scraping."""

    def __init__(self, role_slugs: list[str] | None = None) -> None:
        self._roles = role_slugs or ROLE_SLUGS

    def collect(self, **kwargs) -> list[RawJob]:
        results: list[RawJob] = []
        seen_urls: set[str] = set()

        for i, slug in enumerate(self._roles):
            jobs = self._fetch_role_page(slug)
            new = 0
            for job in jobs:
                if job.source_url not in seen_urls:
                    seen_urls.add(job.source_url)
                    results.append(job)
                    new += 1
            logger.info("Wellfound [%s]: +%d jobs", slug, new)
            if i < len(self._roles) - 1:
                time.sleep(DELAY)

        logger.info("Wellfound: collected %d unique jobs", len(results))
        return results

    def _fetch_role_page(self, slug: str) -> list[RawJob]:
        url = f"{BASE_URL}/role/l/{slug}"
        try:
            r = httpx.get(
                url,
                timeout=TIMEOUT,
                headers={
                    "User-Agent": "JobeAI/1.0 (job market research)",
                    "Accept": "text/html",
                },
                follow_redirects=True,
            )
            if r.status_code in (403, 429):
                logger.warning("Wellfound: rate limited on %s (%d)", slug, r.status_code)
                return []
            r.raise_for_status()
        except Exception as exc:
            logger.warning("Wellfound: fetch error for %s — %s", slug, exc)
            return []

        json_ld_items = _extract_json_ld(r.text)
        jobs: list[RawJob] = []

        for item in json_ld_items:
            job = self._map_json_ld(item)
            if job:
                jobs.append(job)

        return jobs

    @staticmethod
    def _map_json_ld(item: dict) -> Optional[RawJob]:
        if item.get("@type") != "JobPosting":
            return None

        title = (item.get("title") or "").strip()
        if not title:
            return None

        source_url = (item.get("url") or "").strip()
        if not source_url:
            return None

        # Company
        org = item.get("hiringOrganization") or {}
        company = (org.get("name") or "").strip() or "Unknown Startup"

        # Location
        loc = item.get("jobLocation") or {}
        address = loc.get("address") or {}
        if isinstance(address, dict):
            locality = address.get("addressLocality", "")
            region = address.get("addressRegion", "")
            country_code = address.get("addressCountry", "US")
            location = ", ".join(filter(None, [locality, region])) or "Remote"
        else:
            location = "Remote"
            country_code = "US"

        if isinstance(country_code, dict):
            country_code = country_code.get("name", "US")
        country_code = str(country_code)[:2].upper() or "US"

        # Remote type
        loc_type = (item.get("jobLocationType") or "").lower()
        remote_type = "remote" if "remote" in loc_type else "hybrid"

        # Description
        description = (item.get("description") or "")[:3000]

        # Salary
        salary_min: Optional[float] = None
        salary_max: Optional[float] = None
        base_salary = item.get("baseSalary") or {}
        value = base_salary.get("value") or {}
        if isinstance(value, dict):
            try:
                raw_min = value.get("minValue")
                raw_max = value.get("maxValue")
                if raw_min is not None:
                    salary_min = float(raw_min)
                if raw_max is not None:
                    salary_max = float(raw_max)
            except (ValueError, TypeError):
                pass

        currency = "USD"
        if isinstance(base_salary, dict):
            currency = base_salary.get("currency", "USD") or "USD"

        # Posted date
        posted_date: Optional[datetime] = None
        date_posted = item.get("datePosted")
        if date_posted:
            try:
                posted_date = datetime.fromisoformat(
                    str(date_posted).replace("Z", "+00:00")
                )
            except ValueError:
                pass

        return RawJob(
            title       = title,
            source      = "wellfound",
            source_url  = source_url,
            company     = company,
            country     = country_code,
            location    = location,
            description = description,
            salary_min  = salary_min,
            salary_max  = salary_max,
            posted_date = posted_date,
            extra       = {"is_startup": True},
        )
