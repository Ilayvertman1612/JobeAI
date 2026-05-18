"""
Lever job board collector.

Fetches jobs from company boards hosted on Lever — no auth for GET.
API: https://api.lever.co/v0/postings/{company}?mode=json

This complements the Greenhouse collector with companies that use
Lever as their ATS.

Lever field → RawJob mapping
-----------------------------
id              → extra["source_id"]
text            → title
categories.team → extra["team"]
categories.location → location
categories.commitment → extra["commitment"]
descriptionPlain → description
hostedUrl       → source_url
createdAt       → posted_date (unix ms)
"""

import logging
import time
from datetime import datetime, timezone
from typing import Optional

import httpx

from jobeai.collectors.base import BaseCollector, RawJob

logger = logging.getLogger(__name__)

BASE_URL      = "https://api.lever.co/v0/postings/{company}"
REQUEST_DELAY = 1.0
TIMEOUT       = 25

# Companies known to host public Lever boards
COMPANIES: list[str] = [
    "coinbase",
    "twitch",
    "robinhood",
    "plaid",
    "okta",
    "brex",
    "ramp",
    "dbt-labs",
    "anduril",
    "databricks",
    "scale-ai",
    "anthropic",
    "openai",
    "rippling",
    "deel",
    "lattice",
    "gusto",
    "airtable",
    "loom",
    "benchling",
]


def _company_display_name(slug: str) -> str:
    """Turn lever slug → human-readable name."""
    overrides: dict[str, str] = {
        "dbt-labs":  "dbt Labs",
        "scale-ai":  "Scale AI",
        "openai":    "OpenAI",
        "coinbase":  "Coinbase",
        "netflix":   "Netflix",
        "robinhood": "Robinhood",
        "plaid":     "Plaid",
        "okta":      "Okta",
        "brex":      "Brex",
        "ramp":      "Ramp",
        "anduril":   "Anduril",
        "databricks": "Databricks",
        "anthropic": "Anthropic",
        "rippling":  "Rippling",
        "deel":      "Deel",
        "lattice":   "Lattice",
        "gusto":     "Gusto",
        "airtable":  "Airtable",
        "loom":      "Loom",
        "twitch":    "Twitch",
        "benchling": "Benchling",
    }
    return overrides.get(slug, slug.replace("-", " ").title())


class LeverCollector(BaseCollector):
    """Collects jobs from company boards hosted on Lever.

    Iterates through COMPANIES list. Companies that don't have a
    Lever board (404) are silently skipped.
    """

    def __init__(self, companies: list[str] | None = None) -> None:
        self._companies = companies or COMPANIES

    def collect(self, **kwargs) -> list[RawJob]:
        results: list[RawJob] = []

        for i, company in enumerate(self._companies):
            page_jobs = self._fetch_company(company)
            results.extend(page_jobs)
            logger.info(
                "Lever [%s]: %d jobs (total so far: %d)",
                company, len(page_jobs), len(results),
            )
            if i < len(self._companies) - 1:
                time.sleep(REQUEST_DELAY)

        logger.info("Lever: collected %d jobs total", len(results))
        return results

    def _fetch_company(self, company: str) -> list[RawJob]:
        url = BASE_URL.format(company=company)
        try:
            r = httpx.get(
                url,
                params={"mode": "json"},
                timeout=TIMEOUT,
                headers={"User-Agent": "JobeAI/1.0"},
            )
            if r.status_code == 404:
                logger.debug("Lever: %s — no board (404), skipping", company)
                return []
            r.raise_for_status()
            data = r.json()
        except httpx.HTTPStatusError:
            return []
        except Exception as exc:
            logger.warning("Lever [%s]: fetch error — %s", company, exc)
            return []

        if not isinstance(data, list):
            return []

        display_name = _company_display_name(company)
        results: list[RawJob] = []
        for item in data:
            job = self._map(item, display_name)
            if job:
                results.append(job)
        return results

    @staticmethod
    def _map(item: dict, company_name: str) -> Optional[RawJob]:
        source_url = (item.get("hostedUrl") or "").strip()
        if not source_url:
            return None

        title = (item.get("text") or "").strip()
        if not title:
            return None

        # Categories
        categories = item.get("categories") or {}
        location = (categories.get("location") or "").strip() or "Remote"
        commitment = (categories.get("commitment") or "").strip()
        team = (categories.get("team") or "").strip()

        # Remote detection
        loc_lower = location.lower()
        remote_type = "hybrid"
        if "remote" in loc_lower:
            remote_type = "remote"
        elif any(x in loc_lower for x in ("on-site", "onsite", "office")):
            remote_type = "onsite"

        # Posted date — Lever uses unix ms
        posted_date: Optional[datetime] = None
        created_at = item.get("createdAt")
        if created_at:
            try:
                posted_date = datetime.fromtimestamp(
                    int(created_at) / 1000, tz=timezone.utc
                )
            except (ValueError, OSError, OverflowError):
                pass

        # Description
        description = (item.get("descriptionPlain") or "").strip()[:5000]

        return RawJob(
            title       = title,
            source      = "lever",
            source_url  = source_url,
            company     = company_name,
            country     = "US",
            location    = location,
            description = description,
            salary_min  = None,
            salary_max  = None,
            posted_date = posted_date,
            extra       = {
                "source_id":  str(item.get("id") or ""),
                "team":       team,
                "commitment": commitment,
            },
        )
