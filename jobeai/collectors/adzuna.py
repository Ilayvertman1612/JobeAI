"""
Adzuna API collector.

Fetches paginated job results and maps them to RawJob objects.
Each country is a separate query — the caller decides which markets to hit.
"""

import logging
from dataclasses import dataclass

import httpx

from jobeai.collectors.base import BaseCollector, RawJob
from jobeai.config.settings import get_settings

logger = logging.getLogger(__name__)

BASE_URL = "https://api.adzuna.com/v1/api/jobs"


@dataclass
class AdzunaQuery:
    keyword: str
    country: str          # Adzuna country code: "us", "gb"
    display_country: str  # Human-readable for storage: "US", "GB"
    pages: int = 3


class AdzunaCollector(BaseCollector):
    def __init__(self):
        settings = get_settings()
        self._app_id  = settings.adzuna_app_id
        self._app_key = settings.adzuna_app_key
        self._pages   = settings.ingestion_pages_per_query

    def collect(self, queries: list[AdzunaQuery] | None = None) -> list[RawJob]:
        if queries is None:
            queries = self._default_queries()

        results: list[RawJob] = []
        for query in queries:
            jobs = self._fetch_query(query)
            results.extend(jobs)
            logger.info("Adzuna [%s/%s]: collected %d jobs", query.keyword, query.country, len(jobs))

        return results

    def _default_queries(self) -> list[AdzunaQuery]:
        pages = self._pages
        return [
            AdzunaQuery("software engineer", "us", "US", pages),
            AdzunaQuery("software engineer", "gb", "GB", pages),
            AdzunaQuery("data scientist",    "us", "US", pages),
            AdzunaQuery("data engineer",     "us", "US", pages),
        ]

    def _fetch_query(self, query: AdzunaQuery) -> list[RawJob]:
        jobs: list[RawJob] = []
        for page in range(1, query.pages + 1):
            raw = self._fetch_page(query.keyword, query.country, page)
            for item in raw:
                job = self._map(item, query.display_country)
                if job:
                    jobs.append(job)
        return jobs

    def _fetch_page(self, keyword: str, country: str, page: int) -> list[dict]:
        url = f"{BASE_URL}/{country}/search/{page}"
        params = {
            "app_id":           self._app_id,
            "app_key":          self._app_key,
            "what":             keyword,
            "results_per_page": 50,
        }
        try:
            r = httpx.get(url, params=params, timeout=15)
            r.raise_for_status()
            return r.json().get("results", [])
        except httpx.HTTPStatusError as e:
            logger.warning("Adzuna HTTP %s on page %d: %s", e.response.status_code, page, e)
            return []
        except Exception as e:
            logger.warning("Adzuna fetch error on page %d: %s", page, e)
            return []

    @staticmethod
    def _map(item: dict, country: str) -> RawJob | None:
        source_url = item.get("redirect_url", "")
        if not source_url:
            return None

        salary_min = item.get("salary_min")
        salary_max = item.get("salary_max")

        return RawJob(
            title       = item.get("title", "").strip(),
            source      = "adzuna",
            source_url  = source_url,
            company     = item.get("company", {}).get("display_name", "Unknown").strip(),
            country     = country,
            location    = item.get("location", {}).get("display_name", "").strip(),
            description = item.get("description", "").strip(),
            salary_min  = float(salary_min) if salary_min else None,
            salary_max  = float(salary_max) if salary_max else None,
        )
