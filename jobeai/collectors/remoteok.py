"""
RemoteOK job board collector.

Fetches jobs from the public RemoteOK API — no API key required.
API: https://remoteok.com/api
Returns a JSON array; the first element is a legal-notice dict — skip it.

RemoteOK field → RawJob mapping
---------------------------------
id           → extra["source_id"]
position     → title
company      → company
location     → location
salary_min   → salary_min  (integer or null)
salary_max   → salary_max  (integer or null)
tags         → extra["tags"]  (linked to job_skills by IngestionService)
description  → description  (HTML stripped)
url          → source_url
date / epoch → posted_date  (unix timestamp)
"""

import logging
from datetime import datetime, timezone
from html.parser import HTMLParser
from typing import Optional

import httpx

from jobeai.collectors.base import BaseCollector, RawJob

logger = logging.getLogger(__name__)

API_URL   = "https://remoteok.com/api"
MAX_JOBS  = 300
TIMEOUT   = 20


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


class RemoteOKCollector(BaseCollector):
    """Collects remote jobs from the RemoteOK public API.

    The API returns all current listings in a single request (~100–400 jobs).
    We take up to MAX_JOBS of the most recent.  All jobs are remote-only.
    """

    def collect(self, **kwargs) -> list[RawJob]:
        try:
            r = httpx.get(
                API_URL,
                timeout=TIMEOUT,
                headers={"User-Agent": "JobeAI/1.0"},
                follow_redirects=True,
            )
            r.raise_for_status()
            items = r.json()
        except Exception as exc:
            logger.error("RemoteOK: fetch error — %s", exc)
            return []

        # First element is a legal-notice dict (no "id" field with integer)
        if items and isinstance(items[0], dict) and not isinstance(items[0].get("id"), int):
            items = items[1:]

        items = items[:MAX_JOBS]

        results: list[RawJob] = []
        for item in items:
            job = self._map(item)
            if job:
                results.append(job)

        logger.info("RemoteOK: collected %d jobs", len(results))
        return results

    @staticmethod
    def _map(item: dict) -> Optional[RawJob]:
        source_url = (item.get("url") or "").strip()
        if not source_url:
            return None

        title = (item.get("position") or "").strip()
        if not title:
            return None

        salary_min: Optional[float] = None
        salary_max: Optional[float] = None
        for field, attr in (("salary_min", "salary_min"), ("salary_max", "salary_max")):
            raw_val = item.get(field)
            if raw_val is not None:
                try:
                    val = float(raw_val)
                    if val > 0:
                        if attr == "salary_min":
                            salary_min = val
                        else:
                            salary_max = val
                except (ValueError, TypeError):
                    pass

        posted_date: Optional[datetime] = None
        for date_key in ("date", "epoch"):
            raw_date = item.get(date_key)
            if raw_date:
                try:
                    posted_date = datetime.fromtimestamp(int(raw_date), tz=timezone.utc)
                    break
                except (ValueError, OSError, OverflowError):
                    pass

        tags = [t for t in (item.get("tags") or []) if isinstance(t, str) and t.strip()]
        location = (item.get("location") or "Worldwide").strip() or "Worldwide"

        # Derive country from location (RemoteOK is a global remote board)
        _loc_lower = location.lower()
        if "worldwide" in _loc_lower or not location or location == "Worldwide":
            _rok_country = "REMOTE"
        elif len(location) == 2 and location.isalpha():
            _rok_country = location.upper()
        else:
            _rok_country = "REMOTE"

        return RawJob(
            title       = title,
            source      = "remoteok",
            source_url  = source_url,
            company     = (item.get("company") or "Unknown").strip() or "Unknown",
            country     = _rok_country,
            location    = location,
            description = _strip_html(item.get("description") or ""),
            salary_min  = salary_min,
            salary_max  = salary_max,
            posted_date = posted_date,
            extra       = {
                "tags":      tags,
                "is_remote": True,
                "source_id": str(item.get("id") or ""),
            },
        )
