"""
Adzuna API collector.

Fetches paginated job results and maps them to RawJob objects.
Supports single-country queries (AdzunaCollector) and global
multi-country sweeps (AdzunaGlobalCollector).
"""

import logging
import time
from dataclasses import dataclass

import httpx

from jobeai.collectors.base import BaseCollector, RawJob
from jobeai.config.settings import get_settings

logger = logging.getLogger(__name__)

BASE_URL = "https://api.adzuna.com/v1/api/jobs"

# All 19 Adzuna-supported country markets
ADZUNA_COUNTRIES = [
    {"code": "us", "name": "United States", "region": "North America"},
    {"code": "gb", "name": "United Kingdom", "region": "Europe"},
    {"code": "ca", "name": "Canada",         "region": "North America"},
    {"code": "au", "name": "Australia",      "region": "Asia-Pacific"},
    {"code": "de", "name": "Germany",        "region": "Europe"},
    {"code": "fr", "name": "France",         "region": "Europe"},
    {"code": "nl", "name": "Netherlands",    "region": "Europe"},
    {"code": "be", "name": "Belgium",        "region": "Europe"},
    {"code": "at", "name": "Austria",        "region": "Europe"},
    {"code": "ch", "name": "Switzerland",    "region": "Europe"},
    {"code": "it", "name": "Italy",          "region": "Europe"},
    {"code": "pl", "name": "Poland",         "region": "Europe"},
    {"code": "se", "name": "Sweden",         "region": "Europe"},  # Adzuna supported
    {"code": "nz", "name": "New Zealand",    "region": "Asia-Pacific"},
    {"code": "sg", "name": "Singapore",      "region": "Asia-Pacific"},
    {"code": "in", "name": "India",          "region": "Asia-Pacific"},
    {"code": "br", "name": "Brazil",         "region": "Latin America"},
    {"code": "mx", "name": "Mexico",         "region": "Latin America"},
    {"code": "za", "name": "South Africa",   "region": "Africa"},
]

# Map Adzuna country code → ISO 2-letter country code stored in DB
_CODE_TO_DISPLAY = {c["code"]: c["code"].upper() for c in ADZUNA_COUNTRIES}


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
            if raw is None:
                # 404 — country/endpoint not available, stop paging
                break
            for item in raw:
                job = self._map(item, query.display_country)
                if job:
                    jobs.append(job)
        return jobs

    def _fetch_page(self, keyword: str, country: str, page: int) -> list[dict] | None:
        """Return a list of job dicts, or None if the country endpoint returned 404."""
        url = f"{BASE_URL}/{country}/search/{page}"
        params = {
            "app_id":           self._app_id,
            "app_key":          self._app_key,
            "what":             keyword,
            "results_per_page": 50,
        }
        try:
            r = httpx.get(url, params=params, timeout=15)
            if r.status_code == 404:
                logger.warning("Adzuna 404 for country=%s — skipping", country)
                return None
            r.raise_for_status()
            return r.json().get("results", [])
        except httpx.HTTPStatusError as e:
            logger.warning("Adzuna HTTP %s on page %d: %s", e.response.status_code, page, e)
            return []
        except Exception as e:
            logger.warning("Adzuna fetch error on page %d: %s", page, e)
            return []

    def collect_global(
        self,
        keywords: list[str] | None = None,
        pages_per_country: int = 2,
    ) -> list[RawJob]:
        """Sweep all 19 Adzuna countries for the given keywords."""
        if keywords is None:
            keywords = ["software engineer", "data scientist", "data engineer", "product manager"]

        queries = [
            AdzunaQuery(kw, c["code"], _CODE_TO_DISPLAY[c["code"]], pages_per_country)
            for c in ADZUNA_COUNTRIES
            for kw in keywords
        ]

        results: list[RawJob] = []
        seen_countries: set[str] = set()

        for query in queries:
            jobs = self._fetch_query(query)
            results.extend(jobs)
            if query.country not in seen_countries:
                seen_countries.add(query.country)
                logger.info(
                    "Adzuna global — started country %s (%s)",
                    query.country.upper(), query.keyword,
                )
            # Polite delay between requests to avoid rate-limiting
            time.sleep(0.3)

        logger.info("Adzuna global: %d total jobs from %d countries", len(results), len(seen_countries))
        return results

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


class AdzunaGlobalCollector(AdzunaCollector):
    """Drop-in collector that runs the full 19-country global sweep."""

    def collect(self, **kwargs) -> list[RawJob]:  # type: ignore[override]
        pages = kwargs.get("pages_per_country", 2)
        keywords = kwargs.get("keywords", None)
        return self.collect_global(keywords=keywords, pages_per_country=pages)
