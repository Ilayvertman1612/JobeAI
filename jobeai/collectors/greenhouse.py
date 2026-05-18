"""
Greenhouse job board collector.

Fetches jobs from real company boards hosted on Greenhouse — no auth for GET.
API: https://boards-api.greenhouse.io/v1/boards/{company}/jobs?content=true

Greenhouse field → RawJob mapping
-----------------------------------
id           → extra["source_id"]
title        → title
location.name→ location
content      → description (HTML stripped)
absolute_url → source_url
updated_at   → posted_date
company slug → company name (title-cased)
"""

import logging
import time
from datetime import datetime
from html.parser import HTMLParser
from typing import Optional

import httpx

from jobeai.collectors.base import BaseCollector, RawJob

logger = logging.getLogger(__name__)

BASE_URL      = "https://boards-api.greenhouse.io/v1/boards/{company}/jobs"
REQUEST_DELAY = 1.0   # seconds between company requests
TIMEOUT       = 15

COMPANIES: list[str] = [
    "stripe", "airbnb", "notion", "figma", "linear",
    "vercel", "supabase", "discord", "shopify", "hubspot",
    "datadog", "cloudflare", "mongodb", "elastic", "hashicorp",
    "twilio", "sendgrid", "segment", "mixpanel", "amplitude",
    "grafana-labs", "retool", "railway", "planetscale", "cockroachlabs",
    "snyk", "gitlabcom", "sourcegraph", "sentry", "launchdarkly",
    "pagerduty", "postman", "mux", "fly", "neon",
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


def _company_display_name(slug: str) -> str:
    """Turn 'hashicorp' → 'HashiCorp', 'sendgrid' → 'SendGrid', etc."""
    overrides: dict[str, str] = {
        "hashicorp":     "HashiCorp",
        "sendgrid":      "SendGrid",
        "mongodb":       "MongoDB",
        "hubspot":       "HubSpot",
        "datadog":       "Datadog",
        "cloudflare":    "Cloudflare",
        "mixpanel":      "Mixpanel",
        "amplitude":     "Amplitude",
        "supabase":      "Supabase",
        "airbnb":        "Airbnb",
        "grafana-labs":  "Grafana Labs",
        "planetscale":   "PlanetScale",
        "cockroachlabs": "CockroachDB",
        "gitlabcom":     "GitLab",
        "sourcegraph":   "Sourcegraph",
        "launchdarkly":  "LaunchDarkly",
        "pagerduty":     "PagerDuty",
        "postman":       "Postman",
    }
    return overrides.get(slug, slug.title())


_COUNTRY_HINTS = {
    "uk": "GB", "london": "GB", "manchester": "GB", "edinburgh": "GB",
    "united kingdom": "GB", "england": "GB",
    "berlin": "DE", "germany": "DE", "munich": "DE", "hamburg": "DE",
    "paris": "FR", "france": "FR", "lyon": "FR",
    "amsterdam": "NL", "netherlands": "NL",
    "toronto": "CA", "canada": "CA", "vancouver": "CA", "montreal": "CA",
    "sydney": "AU", "australia": "AU", "melbourne": "AU",
    "singapore": "SG",
    "india": "IN", "bangalore": "IN", "mumbai": "IN", "hyderabad": "IN",
    "dublin": "IE", "ireland": "IE",
    "remote": "REMOTE", "worldwide": "REMOTE", "anywhere": "REMOTE",
}


def _extract_country(location: str) -> str:
    """Infer ISO country code from Greenhouse location string."""
    if not location:
        return "US"
    loc = location.lower()
    for hint, code in _COUNTRY_HINTS.items():
        if hint in loc:
            return code
    return "US"


def _infer_role_category(title: str) -> Optional[str]:
    t = title.lower()
    if any(x in t for x in ("data scientist", "data analyst", "ml engineer",
                              "machine learning", "analytics engineer", "data engineer")):
        return "data"
    if any(x in t for x in ("devops", "sre", "site reliability", "infrastructure",
                              "platform engineer", "cloud engineer", "kubernetes")):
        return "devops"
    if any(x in t for x in ("product designer", "ux designer", "ui designer",
                              "visual designer", "design lead")):
        return "design"
    if any(x in t for x in ("product manager", "product owner", "director of product")):
        return "product"
    if any(x in t for x in ("software engineer", "backend engineer", "frontend engineer",
                              "full stack", "fullstack", "mobile engineer", "ios engineer",
                              "android engineer", "web developer", "developer")):
        return "software_engineering"
    return None


class GreenhouseCollector(BaseCollector):
    """Collects jobs from real company boards on Greenhouse.

    Iterates through COMPANIES list.  Companies that don't have a
    Greenhouse board (404) are silently skipped.
    """

    def __init__(self, companies: list[str] | None = None) -> None:
        self._companies = companies or COMPANIES

    def collect(self, **kwargs) -> list[RawJob]:
        results: list[RawJob] = []

        for i, company in enumerate(self._companies):
            page_jobs = self._fetch_company(company)
            results.extend(page_jobs)
            logger.info(
                "Greenhouse [%s]: %d jobs (total so far: %d)",
                company, len(page_jobs), len(results),
            )
            if i < len(self._companies) - 1:
                time.sleep(REQUEST_DELAY)

        logger.info("Greenhouse: collected %d jobs total", len(results))
        return results

    def _fetch_company(self, company: str) -> list[RawJob]:
        url = BASE_URL.format(company=company)
        try:
            r = httpx.get(
                url,
                params={"content": "true"},
                timeout=TIMEOUT,
                headers={"User-Agent": "JobeAI/1.0"},
            )
            if r.status_code == 404:
                logger.debug("Greenhouse: %s — no board (404), skipping", company)
                return []
            r.raise_for_status()
            data = r.json()
        except httpx.HTTPStatusError:
            return []
        except Exception as exc:
            logger.warning("Greenhouse [%s]: fetch error — %s", company, exc)
            return []

        jobs_data = data.get("jobs") or []
        display_name = _company_display_name(company)

        results: list[RawJob] = []
        for item in jobs_data:
            job = self._map(item, display_name)
            if job:
                results.append(job)
        return results

    @staticmethod
    def _map(item: dict, company_name: str) -> Optional[RawJob]:
        source_url = (item.get("absolute_url") or "").strip()
        if not source_url:
            return None

        title = (item.get("title") or "").strip()
        if not title:
            return None

        # Location
        loc_obj = item.get("location") or {}
        location = (loc_obj.get("name") or "").strip() if isinstance(loc_obj, dict) else ""

        # Posted date
        posted_date: Optional[datetime] = None
        updated_at = item.get("updated_at") or item.get("updated_at")
        if updated_at:
            try:
                posted_date = datetime.fromisoformat(
                    str(updated_at).replace("Z", "+00:00")
                )
            except ValueError:
                pass

        return RawJob(
            title         = title,
            source        = "greenhouse",
            source_url    = source_url,
            company       = company_name,
            country       = _extract_country(location),
            location      = location,
            description   = _strip_html(item.get("content") or ""),
            salary_min    = None,
            salary_max    = None,
            posted_date   = posted_date,
            role_category = _infer_role_category(title),
            extra         = {
                "source_id": str(item.get("id") or ""),
                "tags":      [],
            },
        )
