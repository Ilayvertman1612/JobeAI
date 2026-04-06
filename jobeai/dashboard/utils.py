"""
Shared display helpers for JobeAI dashboard pages.

All functions are pure (no Streamlit calls) so they can be
imported anywhere without side-effects.
"""

from __future__ import annotations

from datetime import datetime, timezone

import pandas as pd


def fmt_salary(val_min, val_max) -> str:
    """Format a salary range as a human-readable string."""
    def _ok(v) -> bool:
        try:
            return v is not None and not pd.isna(v) and float(v) > 0
        except (TypeError, ValueError):
            return False

    has_min, has_max = _ok(val_min), _ok(val_max)
    if has_min and has_max:
        return f"${int(float(val_min)):,} \u2013 ${int(float(val_max)):,}"
    if has_max:
        return f"Up to ${int(float(val_max)):,}"
    if has_min:
        return f"From ${int(float(val_min)):,}"
    return "Salary not disclosed"


def fmt_location(loc) -> str:
    """Return a display-safe location string."""
    if not loc:
        return "Location not specified"
    s = str(loc).strip()
    return s if s and s.lower() not in ("none", "nan", "nat") else "Location not specified"


def fmt_company(name) -> str:
    """Return a display-safe company name."""
    if not name:
        return "Company not listed"
    s = str(name).strip()
    return s if s and s.lower() not in ("none", "nan", "nat") else "Company not listed"


def fmt_date(dt) -> str:
    """Return a human-readable relative date string."""
    if dt is None:
        return "Date unknown"
    try:
        if hasattr(dt, "tzinfo") and dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        now = datetime.now(timezone.utc)
        days = (now - dt).days
        if days == 0:
            return "Today"
        if days == 1:
            return "Yesterday"
        if days < 7:
            return f"{days} days ago"
        if days < 30:
            return f"{days // 7} weeks ago"
        return dt.strftime("%b %d, %Y")
    except Exception:
        return "Recently"


def safe_int(val, fallback: int = 0) -> int:
    """Convert val to int, returning fallback for None/NaN/non-numeric."""
    try:
        if val is None:
            return fallback
        if pd.isna(val):
            return fallback
        return int(float(val))
    except (TypeError, ValueError):
        return fallback


_FLAG_MAP: dict[str, str] = {
    "US": "🇺🇸", "GB": "🇬🇧", "CA": "🇨🇦", "AU": "🇦🇺",
    "DE": "🇩🇪", "FR": "🇫🇷", "NL": "🇳🇱", "BE": "🇧🇪",
    "AT": "🇦🇹", "CH": "🇨🇭", "IT": "🇮🇹", "PL": "🇵🇱",
    "SE": "🇸🇪", "NZ": "🇳🇿", "SG": "🇸🇬", "IN": "🇮🇳",
    "BR": "🇧🇷", "MX": "🇲🇽", "ZA": "🇿🇦", "JP": "🇯🇵",
    "ES": "🇪🇸", "PT": "🇵🇹", "IL": "🇮🇱", "AE": "🇦🇪",
    "HK": "🇭🇰", "KR": "🇰🇷", "TW": "🇹🇼", "NG": "🇳🇬",
    "REMOTE": "🌐",
}


def get_flag(country_code: str) -> str:
    """Return the flag emoji for a given ISO 2-letter country code."""
    if not country_code:
        return "🌐"
    return _FLAG_MAP.get(str(country_code).upper(), "🏳️")


def strip_html(text: str, max_length: int = 200) -> str:
    """Strip all HTML tags and entities from text, truncate to max_length."""
    if not text:
        return ""

    import re
    import html

    text = str(text)

    # Decode entities FIRST so &lt;div&gt; becomes <div> before tag-stripping
    text = html.unescape(text)

    # Remove script and style blocks entirely
    text = re.sub(
        r'<(script|style)[^>]*>.*?</(script|style)>',
        ' ', text, flags=re.DOTALL | re.IGNORECASE
    )

    # Replace block elements with spaces for readability
    text = re.sub(
        r'<(br|p|div|li|tr|h[1-6])[^>]*>',
        ' ', text, flags=re.IGNORECASE
    )

    # Remove ALL remaining HTML tags
    text = re.sub(r'<[^>]+>', '', text)

    # Second pass: catch any entities that were nested inside decoded tags
    text = html.unescape(text)

    # Clean up whitespace
    text = re.sub(r'[ \t]+', ' ', text)
    text = re.sub(r'\n\s*\n', '\n', text)
    text = text.strip()

    # Truncate cleanly at word boundary
    if len(text) > max_length:
        text = text[:max_length]
        last_space = text.rfind(' ')
        if last_space > max_length * 0.8:
            text = text[:last_space]
        text = text.rstrip('.,;:') + '...'

    return text if text else "No description available"
