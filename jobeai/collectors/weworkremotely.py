"""
We Work Remotely RSS collector.

Fetches remote tech jobs from WeWorkRemotely category RSS feeds.
No API key required.

Feeds
-----
- Programming:      /categories/remote-programming-jobs.rss
- DevOps/SysAdmin:  /categories/remote-devops-sysadmin-jobs.rss
- Design:           /categories/remote-design-jobs.rss
- Product:          /categories/remote-product-jobs.rss
"""

import logging
import time
import xml.etree.ElementTree as ET
from datetime import datetime
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from typing import Optional

import httpx

from jobeai.collectors.base import BaseCollector, RawJob

logger = logging.getLogger(__name__)

BASE = "https://weworkremotely.com/categories"
FEEDS = [
    "remote-programming-jobs.rss",
    "remote-devops-sysadmin-jobs.rss",
    "remote-design-jobs.rss",
    "remote-product-jobs.rss",
]
TIMEOUT = 20
DELAY   = 1.0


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


def _parse_rfc2822(date_str: str) -> Optional[datetime]:
    """Parse RFC 2822 date from RSS pubDate."""
    if not date_str:
        return None
    try:
        return parsedate_to_datetime(date_str)
    except Exception:
        return None


def _parse_company_title(raw_title: str) -> tuple[str, str]:
    """Split 'Company: Job Title' into (company, title)."""
    if ":" in raw_title:
        parts = raw_title.split(":", 1)
        return parts[0].strip(), parts[1].strip()
    return "Unknown", raw_title.strip()


class WeWorkRemotelyCollector(BaseCollector):
    """Collects remote jobs from We Work Remotely RSS feeds."""

    def collect(self, **kwargs) -> list[RawJob]:
        results: list[RawJob] = []
        seen_urls: set[str] = set()

        for i, feed_name in enumerate(FEEDS):
            url = f"{BASE}/{feed_name}"
            batch = self._fetch_feed(url)
            new = 0
            for job in batch:
                if job.source_url not in seen_urls:
                    seen_urls.add(job.source_url)
                    results.append(job)
                    new += 1
            logger.info("WWR [%s]: +%d jobs", feed_name, new)
            if i < len(FEEDS) - 1:
                time.sleep(DELAY)

        logger.info("WeWorkRemotely: collected %d unique jobs", len(results))
        return results

    def _fetch_feed(self, url: str) -> list[RawJob]:
        try:
            r = httpx.get(
                url,
                timeout=TIMEOUT,
                headers={"User-Agent": "JobeAI/1.0"},
                follow_redirects=True,
            )
            r.raise_for_status()
        except Exception as exc:
            logger.warning("WWR: fetch error for %s — %s", url, exc)
            return []

        try:
            root = ET.fromstring(r.text)
        except ET.ParseError as exc:
            logger.warning("WWR: XML parse error for %s — %s", url, exc)
            return []

        jobs: list[RawJob] = []
        for item in root.findall(".//item"):
            job = self._map_item(item)
            if job:
                jobs.append(job)
        return jobs

    @staticmethod
    def _map_item(item: ET.Element) -> Optional[RawJob]:
        link = (item.findtext("link") or "").strip()
        if not link:
            return None

        raw_title = (item.findtext("title") or "").strip()
        if not raw_title:
            return None

        company, title = _parse_company_title(raw_title)
        description = _strip_html(item.findtext("description") or "")
        posted_date = _parse_rfc2822(item.findtext("pubDate") or "")

        # Try to get region from RSS (varies by feed version)
        region = (item.findtext("region") or "").strip() or "Worldwide"

        return RawJob(
            title       = title,
            source      = "weworkremotely",
            source_url  = link,
            company     = company,
            country     = "US",
            location    = region,
            description = description,
            salary_min  = None,
            salary_max  = None,
            posted_date = posted_date,
            extra       = {"is_remote": True},
        )
