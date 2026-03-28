"""
JobeAI Search Engine — parses free-text queries and returns structured results.

Design:
  1. parse_query(q)         → ParsedQuery (extracted intents)
  2. execute_search(df, pq) → filtered DataFrame
  3. get_suggestions(q, df) → context-aware suggestion list

The engine is purely in-memory (Pandas-based) so it works with the cached
DataFrame from browse_jobs() — no extra DB round-trips.
"""

import re
from dataclasses import dataclass, field
from typing import Optional

import pandas as pd

from jobeai.processing.skill_extractor import SKILL_DICTIONARY

# ── Lookup tables ──────────────────────────────────────────────────────────────

# Flat map: lowercase → canonical display name
_SKILL_MAP: dict[str, str] = {
    s.lower(): s
    for skills in SKILL_DICTIONARY.values()
    for s in skills
}

# Seniority keyword → canonical label
_SENIORITY_MAP: dict[str, str] = {
    "senior":       "senior",
    "sr":           "senior",
    "junior":       "junior",
    "jr":           "junior",
    "entry level":  "junior",
    "entry-level":  "junior",
    "graduate":     "junior",
    "mid":          "mid",
    "middle":       "mid",
    "intermediate": "mid",
    "lead":         "lead",
    "tech lead":    "lead",
    "team lead":    "lead",
    "principal":    "staff",
    "staff":        "staff",
    "director":     "director",
    "vp":           "director",
    "head of":      "director",
}

# Intent markers
_INTENT_PATTERNS: list[tuple[re.Pattern, str]] = [
    (re.compile(r"\b(demand|trend|growth|how popular|adoption)\b", re.I), "demand"),
    (re.compile(r"\b(top|best|leading|biggest)\s+(compan|employer|recruiter)", re.I), "companies"),
    (re.compile(r"\b(salary|pay|compensation|earn|income|how much)\b", re.I), "salary"),
]

# Salary extractor: $80k, $80,000, 80k, 80000
_SALARY_RE = re.compile(r"\$?([\d,]+)\s*k?\b", re.I)

# Location: "in Berlin", "at New York", "near London"
_LOC_RE = re.compile(r"\b(?:in|at|near|based in)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)")

# Stop words to exclude from keyword tokens
_STOP = frozenset({
    "jobs", "job", "role", "roles", "position", "opening", "for", "in", "at",
    "the", "a", "an", "and", "or", "with", "using", "that", "has", "have",
    "top", "best", "leading", "demand", "trend", "companies", "salary", "pay",
    "remote", "hybrid", "onsite", "engineer", "developer", "manager", "analyst",
})


# ── Data class ─────────────────────────────────────────────────────────────────

@dataclass
class ParsedQuery:
    """Structured representation of a free-text search query."""
    raw:        str
    skills:     list[str]       = field(default_factory=list)
    seniority:  Optional[str]   = None
    salary_min: Optional[float] = None
    location:   Optional[str]   = None
    intent:     str             = "jobs"   # jobs | demand | companies | salary
    tokens:     list[str]       = field(default_factory=list)

    @property
    def has_filters(self) -> bool:
        return bool(self.skills or self.seniority or self.salary_min or self.location or self.tokens)

    def describe(self) -> str:
        """Human-readable one-liner describing the parsed query."""
        parts = []
        if self.seniority:
            parts.append(self.seniority.title())
        if self.skills:
            parts.append(" + ".join(self.skills))
        if self.tokens:
            parts.append(" ".join(self.tokens))
        if self.location:
            parts.append(f"in {self.location}")
        if self.salary_min:
            parts.append(f"${int(self.salary_min/1000)}k+")
        return " · ".join(parts) if parts else self.raw


# ── Parser ─────────────────────────────────────────────────────────────────────

def parse_query(q: str) -> ParsedQuery:
    """
    Extract structured intents from a free-text query.

    Examples:
        "Python jobs in Berlin"    → skills=[Python], location=Berlin
        "senior ML $150k"          → seniority=senior, skills=[ML], salary_min=150000
        "AWS demand"               → skills=[AWS], intent=demand
        "top hiring companies"     → intent=companies
    """
    q = q.strip()
    pq = ParsedQuery(raw=q)
    q_lower = q.lower()

    # 1. Detect intent
    for pattern, label in _INTENT_PATTERNS:
        if pattern.search(q):
            pq.intent = label
            break

    # 2. Detect skills (word-boundary match against full skill dictionary)
    for lower, canonical in sorted(_SKILL_MAP.items(), key=lambda x: -len(x[0])):
        if re.search(rf"\b{re.escape(lower)}\b", q_lower):
            if canonical not in pq.skills:
                pq.skills.append(canonical)

    # 3. Detect seniority (longest match first to handle "tech lead" before "lead")
    for keyword, label in sorted(_SENIORITY_MAP.items(), key=lambda x: -len(x[0])):
        if re.search(rf"\b{re.escape(keyword)}\b", q_lower):
            pq.seniority = label
            break

    # 4. Detect salary — convert "150k" → 150000, "$80,000" → 80000
    salary_nums = []
    for m in _SALARY_RE.finditer(q):
        raw_num = m.group(1).replace(",", "")
        val = float(raw_num)
        # Check for K suffix immediately after the match
        after = q[m.end():m.end()+1].lower()
        if after == "k" or val < 500:   # heuristic: bare numbers < 500 are "k" amounts
            val *= 1000
        salary_nums.append(val)
    if salary_nums:
        pq.salary_min = min(salary_nums)

    # 5. Detect location
    loc_m = _LOC_RE.search(q)
    if loc_m:
        pq.location = loc_m.group(1)

    # 6. Remaining tokens (generic keyword search)
    used = set()
    for s in pq.skills:
        used.update(s.lower().split())
    if pq.seniority:
        used.update(pq.seniority.lower().split())
    if pq.location:
        used.update(pq.location.lower().split())

    pq.tokens = [
        w.strip(".,!?") for w in q.split()
        if w.lower().strip(".,!?") not in _STOP
        and w.lower().strip(".,!?") not in used
        and not re.match(r"^\$?[\d,]+k?$", w, re.I)
        and len(w.strip(".,!?")) > 1
    ]

    return pq


# ── Search executor ────────────────────────────────────────────────────────────

def execute_search(df: pd.DataFrame, pq: ParsedQuery) -> pd.DataFrame:
    """
    Apply a ParsedQuery to a jobs DataFrame.
    Each filter is additive (AND logic).
    """
    result = df.copy()

    # Skill filter — title or description must mention each required skill
    for skill in pq.skills:
        mask = (
            result["title"].str.contains(skill, case=False, na=False)
            | result["description"].str.contains(skill, case=False, na=False)
        )
        result = result[mask]

    # Seniority
    if pq.seniority:
        result = result[result["seniority"] == pq.seniority]

    # Salary — match jobs where any disclosed figure meets the threshold
    if pq.salary_min:
        result = result[
            (result["salary_min"].fillna(0) >= pq.salary_min)
            | (result["salary_max"].fillna(0) >= pq.salary_min)
        ]

    # Location
    if pq.location:
        result = result[
            result["location"].str.contains(pq.location, case=False, na=False)
        ]

    # Generic keyword tokens — search title, company, location
    for token in pq.tokens:
        mask = (
            result["title"].str.contains(token, case=False, na=False)
            | result["company"].str.contains(token, case=False, na=False)
            | result["location"].str.contains(token, case=False, na=False)
            | result["description"].str.contains(token, case=False, na=False)
        )
        result = result[mask]

    return result


# ── Suggestion engine ──────────────────────────────────────────────────────────

def get_suggestions(partial: str, df: pd.DataFrame, limit: int = 6) -> list[dict]:
    """
    Generate context-aware suggestions for a partial query.
    Returns dicts with keys: icon, text, (optional) count.
    """
    p = partial.lower().strip()

    # Default suggestions when query is empty/very short
    if len(p) < 2:
        return [
            {"icon": "💼", "text": "Remote software engineer"},
            {"icon": "⚡", "text": "Python data scientist"},
            {"icon": "🚀", "text": "Senior backend $150k"},
            {"icon": "☁️",  "text": "AWS cloud engineer"},
            {"icon": "🤖", "text": "Machine learning engineer"},
            {"icon": "🏢", "text": "Top hiring companies"},
        ]

    suggestions: list[dict] = []
    seen: set[str] = set()

    def _add(icon: str, text: str, count: Optional[int] = None) -> None:
        if text.lower() not in seen and len(suggestions) < limit:
            seen.add(text.lower())
            entry: dict = {"icon": icon, "text": text}
            if count is not None:
                entry["count"] = count
            suggestions.append(entry)

    # Skill matches
    matched_skills = [
        canonical for lower, canonical in _SKILL_MAP.items()
        if p in lower and len(lower) <= len(p) + 8
    ][:3]

    for skill in matched_skills:
        count = int(df["description"].str.contains(skill, case=False, na=False).sum())
        _add("⚡", f"{skill} engineer jobs", count)
        _add("📈", f"{skill} demand trend")
        _add("🏢", f"Companies hiring {skill} devs")

    # Company name matches
    if len(p) >= 3:
        co_matches = df[
            df["company"].str.contains(re.escape(partial), case=False, na=False)
        ]["company"].value_counts().head(2)
        for company, count in co_matches.items():
            _add("🏢", f"{company} open roles", int(count))

    # Salary-flavored query
    if re.match(r"^\$?[\d,]+k?$", partial, re.I):
        _add("💰", f"Jobs paying {partial}+")
        _add("💰", f"Senior roles ${partial.strip('$')}")

    # Seniority-flavored
    for keyword in list(_SENIORITY_MAP.keys())[:6]:
        if keyword.startswith(p):
            _add("🎯", f"{keyword.title()} engineer jobs")
            _add("🎯", f"{keyword.title()} Python developer")

    # Generic fallback
    if not suggestions:
        _add("💼", f"{partial.title()} jobs")
        _add("🌍", f"Remote {partial.lower()} roles")
        _add("💰", f"Senior {partial.lower()} $120k+")
        _add("📊", f"{partial.title()} demand analysis")

    return suggestions[:limit]
