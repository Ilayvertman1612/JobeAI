"""
Reed.co.uk API collector.

Fetches UK professional jobs from the Reed public API.
Requires a free API key: https://www.reed.co.uk/developers/jobseeker

Reed is the UK's largest job board — provides strong GB coverage to complement
Adzuna and The Muse.  Salaries are in GBP (annual).

Reed field → RawJob mapping
------------------------------
jobUrl            → source_url  (Reed canonical URL, good dedup key)
jobTitle          → title
employerName      → company
locationName      → location    (country always GB for Reed)
minimumSalary     → salary_min
maximumSalary     → salary_max
date              → posted_date
jobDescription    → description (plain text, lightly HTML)
"""

import logging
from datetime import datetime
from html.parser import HTMLParser
from typing import Optional

import httpx

from jobeai.collectors.base import BaseCollector, RawJob

logger = logging.getLogger(__name__)

BASE_URL      = "https://www.reed.co.uk/api/1.0/search"
RESULTS_MAX   = 100   # Reed's per-request cap


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

class _HTMLStripper(HTMLParser):
    """Minimal HTML → plain-text converter."""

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


# ---------------------------------------------------------------------------
# Collector
# ---------------------------------------------------------------------------

class ReedCollector(BaseCollector):
    """Collects UK tech jobs from the Reed.co.uk API.

    Uses offset-based pagination (resultsToSkip / resultsToTake).

    Args:
        api_key: Reed API key (required).  Free registration at
                 https://www.reed.co.uk/developers/jobseeker
        keywords: List of search terms to query (default: common UK tech roles).
        pages_per_keyword: Number of offset pages per keyword (default 3,
                           i.e. up to 300 jobs per keyword).
    """

    DEFAULT_KEYWORDS = [
        "software engineer",
        "python developer",
        "data engineer",
        "devops engineer",
        "data scientist",
    ]

    def __init__(
        self,
        api_key: str,
        keywords: Optional[list[str]] = None,
        pages_per_keyword: int = 3,
    ) -> None:
        self._api_key  = api_key
        self._keywords = keywords or self.DEFAULT_KEYWORDS
        self._pages    = pages_per_keyword

    def collect(self, **kwargs) -> list[RawJob]:
        results: list[RawJob] = []
        for keyword in self._keywords:
            jobs = self._fetch_keyword(keyword)
            results.extend(jobs)
            logger.info("Reed [%s]: collected %d jobs", keyword, len(jobs))
        return results

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _fetch_keyword(self, keyword: str) -> list[RawJob]:
        jobs: list[RawJob] = []
        for page in range(self._pages):
            skip  = page * RESULTS_MAX
            items = self._fetch_page(keyword, skip)
            if not items:
                break
            for item in items:
                job = self._map(item)
                if job:
                    jobs.append(job)
        return jobs

    def _fetch_page(self, keyword: str, skip: int) -> list[dict]:
        params = {
            "keywords":       keyword,
            "resultsToTake":  RESULTS_MAX,
            "resultsToSkip":  skip,
        }
        try:
            r = httpx.get(
                BASE_URL,
                params=params,
                auth=(self._api_key, ""),   # Reed uses Basic auth: key as username
                timeout=20,
            )
            r.raise_for_status()
            return r.json().get("results", [])
        except httpx.HTTPStatusError as e:
            logger.warning(
                "Reed HTTP %s — keyword '%s' skip=%d: %s",
                e.response.status_code, keyword, skip, e,
            )
            return []
        except Exception as e:
            logger.warning(
                "Reed fetch error — keyword '%s' skip=%d: %s",
                keyword, skip, e,
            )
            return []

    @staticmethod
    def _map(item: dict) -> Optional[RawJob]:
        job_url = item.get("jobUrl", "").strip()
        if not job_url:
            return None

        title = item.get("jobTitle", "").strip()
        if not title:
            return None

        company  = (item.get("employerName") or "Unknown").strip()
        location = (item.get("locationName") or "").strip()

        salary_min = item.get("minimumSalary")
        salary_max = item.get("maximumSalary")

        # Reed reports annual GBP — store as-is; downstream can normalise by currency
        sal_min = float(salary_min) if salary_min else None
        sal_max = float(salary_max) if salary_max else None

        description = _strip_html(item.get("jobDescription") or "")

        posted_date: Optional[datetime] = None
        date_str = item.get("date") or ""
        if date_str:
            for fmt in ("%d/%m/%Y", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
                try:
                    posted_date = datetime.strptime(date_str, fmt)
                    break
                except ValueError:
                    continue

        return RawJob(
            title       = title,
            source      = "reed",
            source_url  = job_url,
            company     = company,
            country     = "GB",   # Reed is UK-only
            location    = location,
            description = description,
            salary_min  = sal_min,
            salary_max  = sal_max,
            posted_date = posted_date,
            extra       = {
                "reed_job_id":   item.get("jobId"),
                "employer_id":   item.get("employerId"),
                "applications":  item.get("applications"),
                "currency":      "GBP",
                "expiration":    item.get("expirationDate"),
            },
        )
