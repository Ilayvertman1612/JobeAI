"""
Hacker News 'Who is Hiring?' collector.

Uses the Algolia HN Search API (free, no auth) to fetch the latest
monthly 'Ask HN: Who is hiring?' thread and extract job postings
from top-level comments.

API docs: https://hn.algolia.com/api
"""

import logging
import re
import time
from datetime import datetime
from html.parser import HTMLParser
from typing import Optional

import httpx

from jobeai.collectors.base import BaseCollector, RawJob

logger = logging.getLogger(__name__)

SEARCH_URL = "https://hn.algolia.com/api/v1/search"
ITEMS_URL  = "https://hn.algolia.com/api/v1/items"
TIMEOUT    = 30


class _HTMLStripper(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self._parts.append(data)

    def get_text(self) -> str:
        return "\n".join(self._parts).strip()


def _strip_html(text: str) -> str:
    if not text:
        return ""
    s = _HTMLStripper()
    s.feed(str(text))
    return s.get_text()[:5000]


def _infer_remote_type(text: str) -> str:
    lower = text.lower()
    if "onsite only" in lower or "on-site only" in lower or "no remote" in lower:
        return "onsite"
    if "hybrid" in lower:
        return "hybrid"
    if "remote" in lower:
        return "remote"
    return "onsite"


def _extract_company(first_line: str) -> str:
    """Extract company name from the first line of an HN job post.

    Common patterns:
      'Acme Corp | Software Engineer | Remote'
      'Acme Corp - Hiring engineers'
      'Acme Corp (https://acme.com) | ...'
    """
    # Strip HTML tags
    line = re.sub(r"<[^>]+>", "", first_line).strip()
    # Try pipe-separated
    if "|" in line:
        return line.split("|")[0].strip()[:100]
    # Try dash-separated
    if " - " in line or " – " in line or " — " in line:
        return re.split(r"\s*[-–—]\s*", line)[0].strip()[:100]
    # Fallback: take first ~3 words
    words = line.split()[:4]
    return " ".join(words)[:100] if words else "HN Company"


def _extract_location(text: str) -> str:
    """Try to find a location mention in the text."""
    # Common patterns: "Location: ...", "Based in ..."
    loc_match = re.search(
        r"(?:location|based in|office in|hq in)[:\s]+([A-Za-z, ]+)",
        text, re.IGNORECASE,
    )
    if loc_match:
        return loc_match.group(1).strip()[:100]
    return "Various"


class HNHiringCollector(BaseCollector):
    """Collects jobs from the latest HN 'Who is hiring?' thread."""

    def __init__(self, max_comments: int = 500) -> None:
        self._max_comments = max_comments

    def collect(self, **kwargs) -> list[RawJob]:
        thread_id = self._find_latest_thread()
        if not thread_id:
            logger.warning("HN Hiring: could not find latest thread")
            return []

        logger.info("HN Hiring: found thread %s", thread_id)
        comments = self._fetch_comments(thread_id)
        logger.info("HN Hiring: fetched %d comments", len(comments))

        results: list[RawJob] = []
        for comment in comments:
            job = self._map_comment(comment, thread_id)
            if job:
                results.append(job)

        logger.info("HN Hiring: extracted %d job postings", len(results))
        return results

    def _find_latest_thread(self) -> Optional[str]:
        """Find the objectID of the latest 'Who is hiring?' thread."""
        try:
            r = httpx.get(
                SEARCH_URL,
                params={
                    "query": "Ask HN: Who is hiring",
                    "tags": "story,ask_hn",
                    "hitsPerPage": 3,
                },
                timeout=TIMEOUT,
            )
            r.raise_for_status()
            hits = r.json().get("hits", [])
            for hit in hits:
                title = (hit.get("title") or "").lower()
                if "who is hiring" in title and "freelancer" not in title:
                    return hit["objectID"]
        except Exception as exc:
            logger.warning("HN Hiring: search error — %s", exc)
        return None

    def _fetch_comments(self, thread_id: str) -> list[dict]:
        """Fetch top-level comments from the thread via Algolia search."""
        all_comments: list[dict] = []
        page = 0
        per_page = 100

        while len(all_comments) < self._max_comments:
            try:
                r = httpx.get(
                    SEARCH_URL,
                    params={
                        "tags": f"comment,story_{thread_id}",
                        "hitsPerPage": per_page,
                        "page": page,
                    },
                    timeout=TIMEOUT,
                )
                r.raise_for_status()
                data = r.json()
                hits = data.get("hits", [])
                if not hits:
                    break
                all_comments.extend(hits)
                page += 1
                time.sleep(0.3)
            except Exception as exc:
                logger.warning("HN Hiring: comment fetch error page %d — %s", page, exc)
                break

        return all_comments[:self._max_comments]

    @staticmethod
    def _map_comment(comment: dict, thread_id: str) -> Optional[RawJob]:
        text = comment.get("comment_text", "")
        if not text or len(text) < 80:
            return None

        # Skip meta-comments (replies, chatter)
        parent_id = comment.get("parent_id")
        story_id = comment.get("story_id")
        if parent_id and str(parent_id) != str(story_id):
            return None

        clean_text = _strip_html(text)
        lines = clean_text.split("\n")
        first_line = lines[0].strip() if lines else ""

        if not first_line or len(first_line) < 5:
            return None

        # Skip if it looks like a question/reply rather than a job post
        lower_first = first_line.lower()
        if lower_first.startswith(("does anyone", "has anyone", "i'm looking for",
                                    "what is", "how do", "thank you", "thanks")):
            return None

        company = _extract_company(first_line)
        remote_type = _infer_remote_type(text)
        location = _extract_location(text)
        comment_id = comment.get("objectID", "")

        # Try to parse creation date
        posted_date: Optional[datetime] = None
        created_at = comment.get("created_at")
        if created_at:
            try:
                posted_date = datetime.fromisoformat(
                    str(created_at).replace("Z", "+00:00")
                )
            except ValueError:
                pass

        return RawJob(
            title       = first_line[:200],
            source      = "hn_hiring",
            source_url  = f"https://news.ycombinator.com/item?id={comment_id}",
            company     = company,
            country     = "US",
            location    = location,
            description = clean_text[:3000],
            salary_min  = None,
            salary_max  = None,
            posted_date = posted_date,
            extra       = {
                "thread_id": thread_id,
                "is_remote": remote_type == "remote",
            },
        )
