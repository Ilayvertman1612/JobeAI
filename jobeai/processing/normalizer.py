"""
Title and location normalisation.

Rules are kept in plain data structures so non-engineers can update them
without touching control flow.
"""

import re

# Maps regex pattern → canonical seniority label
SENIORITY_PATTERNS: list[tuple[str, str]] = [
    (r"\b(staff|principal)\b",                    "staff"),
    (r"\b(director|vp|vice president|head of)\b", "director"),
    (r"\b(lead|tech lead|team lead)\b",            "lead"),
    (r"\b(senior|sr\.?)\b",                       "senior"),
    (r"\b(junior|jr\.?|entry.?level|graduate)\b", "junior"),
    (r"\b(mid|middle|intermediate)\b",            "mid"),
]

# Maps regex pattern → canonical remote label
# Order matters — most specific patterns first
REMOTE_PATTERNS: list[tuple[str, str]] = [
    (r"\b(fully remote|100%\s*remote|remote only|remote.first|remote-first)\b", "remote"),
    (r"\bhybrid\b",                                                              "hybrid"),
    (r"\b(on.?site|in.?office|in.?person)\b",                                   "onsite"),
    # Broad remote catch-all — kept last so "hybrid remote" matches hybrid above
    (r"\b(remote|work from home|wfh|telecommut(e|ing)|distributed team)\b",     "remote"),
]

_SENIORITY_RE = [(re.compile(p, re.IGNORECASE), label) for p, label in SENIORITY_PATTERNS]
_REMOTE_RE    = [(re.compile(p, re.IGNORECASE), label) for p, label in REMOTE_PATTERNS]


def extract_seniority(title: str, description: str = "") -> str | None:
    text = f"{title} {description}"
    for pattern, label in _SENIORITY_RE:
        if pattern.search(text):
            return label
    return None


def extract_remote_type(title: str, description: str = "") -> str | None:
    text = f"{title} {description}"
    for pattern, label in _REMOTE_RE:
        if pattern.search(text):
            return label
    return None


def normalize_location(raw: str) -> str:
    """'San Francisco, CA, United States' → 'San Francisco'"""
    if not raw:
        return ""
    return raw.split(",")[0].strip()


def normalize_title(raw: str) -> str:
    """Strip noise characters, collapse whitespace."""
    title = re.sub(r"[^\w\s&+#./\-]", " ", raw)
    return re.sub(r"\s+", " ", title).strip()
