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
