"""
Jobicy remote-jobs collector.

Uses the free Jobicy API (no auth required):
  GET https://jobicy.com/api/v2/remote-jobs

Parameters
----------
count      : max results per request (1-50, default 50)
geo        : optional region slug (see _GEO_MAP)
industry   : optional industry slug (see _INDUSTRY_MAP)
tag        : optional keyword search term

The API returns up to 50 jobs per call. We make one call per (geo, industry)
combination to maximise coverage without hammering the endpoint.
"""

import logging
import time
from datetime import datetime, timezone

import httpx

from jobeai.collectors.base import BaseCollector, RawJob

logger = logging.getLogger(__name__)

_API_URL = "https://jobicy.com/api/v2/remote-jobs"

# Jobicy region slugs → ISO country codes stored in DB
_GEO_MAP: dict[str, str] = {
    "usa":     "US",
    "canada":  "CA",
    "uk":      "GB",
    "germany": "DE",
    "france":  "FR",
    "spain":   "ES",
    "italy":   "IT",
    "australia": "AU",
    "india":   "IN",
    "brazil":  "BR",
    # empty string = worldwide / no geo filter
    "":        "Remote",
}

# Jobicy industry/tag slugs to query
_INDUSTRIES = [
    "engineering",
    "data-science",
    "product",
    "design",
    "marketing",
    "devops",
    "customer-support",
    "sales",
    "finance",
    "hr",
]

# Seniority hints Jobicy sometimes includes in job type
_LEVEL_MAP: dict[str, str] = {
    "senior":    "senior",
    "sr.":       "senior",
    "lead":      "lead",
    "staff":     "senior",
    "principal": "senior",
    "junior":    "junior",
    "jr.":       "junior",
    "entry":     "junior",
    "manager":   "manager",
    "director":  "director",
    "vp":        "executive",
    "head of":   "executive",
}


def _parse_date(date_str: str | None) -> datetime | None:
    if not date_str:
        return None
    for fmt in ("%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(date_str, fmt)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt
        except ValueError:
            continue
    return None


def _infer_seniority(title: str) -> str | None:
    lower = title.lower()
    for keyword, level in _LEVEL_MAP.items():
        if keyword in lower:
            return level
    return None


class JobicyCollector(BaseCollector):
    """Collect worldwide remote jobs from Jobicy."""

    def __init__(
        self,
        geos: list[str] | None = None,
        industries: list[str] | None = None,
        delay: float = 0.5,
    ):
        # Default: one worldwide pass + a few region-specific passes
        self._geos = geos if geos is not None else ["", "usa", "uk", "germany", "canada", "australia"]
        self._industries = industries if industries is not None else _INDUSTRIES
        self._delay = delay

    def collect(self, **kwargs) -> list[RawJob]:
        results: list[RawJob] = []
        seen_urls: set[str] = set()

        for geo in self._geos:
            for industry in self._industries:
                batch = self._fetch(geo=geo, industry=industry)
                new = 0
                for raw in batch:
                    job = self._map(raw, geo)
                    if job and job.source_url not in seen_urls:
                        seen_urls.add(job.source_url)
                        results.append(job)
                        new += 1
                logger.info("Jobicy [geo=%s industry=%s]: +%d jobs", geo or "worldwide", industry, new)
                time.sleep(self._delay)

        logger.info("Jobicy total: %d unique jobs", len(results))
        return results

    def _fetch(self, geo: str = "", industry: str = "") -> list[dict]:
        params: dict = {"count": 50}
        if geo:
            params["geo"] = geo
        if industry:
            params["industry"] = industry
        try:
            r = httpx.get(_API_URL, params=params, timeout=20)
            r.raise_for_status()
            data = r.json()
            return data.get("jobs", [])
        except httpx.HTTPStatusError as e:
            logger.warning("Jobicy HTTP %s [geo=%s industry=%s]: %s", e.response.status_code, geo, industry, e)
            return []
        except Exception as e:
            logger.warning("Jobicy fetch error [geo=%s industry=%s]: %s", geo, industry, e)
            return []

    @staticmethod
    def _map(item: dict, geo: str) -> RawJob | None:
        url = item.get("url", "").strip()
        if not url:
            return None

        title = item.get("jobTitle", "").strip()
        if not title:
            return None

        company = item.get("companyName", "Unknown").strip()
        location = item.get("jobGeo", "Remote").strip() or "Remote"
        description = item.get("jobDescription", "").strip()
        country = _GEO_MAP.get(geo, "Remote")

        # Salary: Jobicy provides a single string like "$80k - $120k"
        salary_min: float | None = None
        salary_max: float | None = None
        salary_str = item.get("annualSalaryMin") or item.get("annualSalaryMax") or ""
        try:
            raw_min = item.get("annualSalaryMin")
            raw_max = item.get("annualSalaryMax")
            if raw_min:
                salary_min = float(str(raw_min).replace(",", "").replace("$", "").replace("k", "000"))
            if raw_max:
                salary_max = float(str(raw_max).replace(",", "").replace("$", "").replace("k", "000"))
        except (ValueError, TypeError):
            pass

        posted_date = _parse_date(item.get("pubDate"))
        seniority = _infer_seniority(title)

        return RawJob(
            title        = title,
            source       = "jobicy",
            source_url   = url,
            company      = company,
            country      = country,
            location     = location,
            description  = description,
            salary_min   = salary_min,
            salary_max   = salary_max,
            posted_date  = posted_date,
            seniority    = seniority,
        )
