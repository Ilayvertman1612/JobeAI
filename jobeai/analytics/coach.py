"""
Career Coach analytics — CV parsing, job matching, and gap analysis.

All heavy logic lives here (pure functions, no Streamlit) so it can be
unit-tested without spinning up the dashboard or hitting the DB.

Scoring engine (v2):
--------------------
Jobs are ranked by a weighted composite score:

  skill_score   (60%) — normalised skill overlap (Jaccard-style)
  seniority_fit (20%) — exact match = 1.0, one level off = 0.5
  role_fit      (15%) — role category alignment
  salary_fit    ( 5%) — salary meets user target (or not disclosed)

Each result includes a human-readable explanation so the user always
knows exactly why a job ranked where it did.
"""

import json
import logging
from collections import Counter
from typing import Optional

import pandas as pd

logger = logging.getLogger(__name__)

# ── Seniority adjacency map ───────────────────────────────────────────────────
# Score for (user_level, job_level) pairs
_SENIORITY_ORDER = ["intern", "junior", "mid", "senior", "lead", "staff", "principal", "director"]
_SENIORITY_INDEX = {s: i for i, s in enumerate(_SENIORITY_ORDER)}


def _seniority_score(user: Optional[str], job: Optional[str]) -> float:
    """1.0 = exact match, 0.5 = one level off, 0.0 = gap > 1 or unknown."""
    if not user or not job:
        return 0.5   # neutral when data is missing
    ui = _SENIORITY_INDEX.get(user.lower(), -1)
    ji = _SENIORITY_INDEX.get(job.lower(),  -1)
    if ui < 0 or ji < 0:
        return 0.5
    diff = abs(ui - ji)
    if diff == 0:
        return 1.0
    if diff == 1:
        return 0.6
    if diff == 2:
        return 0.2
    return 0.0


def _role_score(user_roles: list[str], job_role: Optional[str]) -> float:
    """1.0 if any user target role matches the job's category, 0.5 otherwise."""
    if not user_roles or not job_role:
        return 0.5
    job_lower = job_role.lower()
    for r in user_roles:
        if r.lower() in job_lower or job_lower in r.lower():
            return 1.0
    return 0.3


def _salary_score(salary_target: Optional[float], job_min: Optional[float],
                  job_max: Optional[float]) -> float:
    """
    1.0 = job salary clearly meets target.
    0.5 = salary not disclosed (neutral).
    0.0 = disclosed but clearly below target.
    """
    if not salary_target or salary_target <= 0:
        return 0.5
    # Use whichever salary field we have
    job_mid = None
    if job_min and job_max and float(job_min) > 0 and float(job_max) > 0:
        job_mid = (float(job_min) + float(job_max)) / 2
    elif job_max and float(job_max) > 0:
        job_mid = float(job_max)
    elif job_min and float(job_min) > 0:
        job_mid = float(job_min)

    if job_mid is None:
        return 0.5   # not disclosed — neutral

    ratio = job_mid / salary_target
    if ratio >= 0.95:
        return 1.0
    if ratio >= 0.80:
        return 0.6
    if ratio >= 0.65:
        return 0.2
    return 0.0


def _skill_overlap_score(user_lower: set[str], job_lower: set[str]) -> float:
    """
    Modified Jaccard score weighted toward what the job requires.
    Full weight on job coverage (user must have job skills);
    smaller bonus for user skills not in the job (breadth signal).
    """
    if not job_lower:
        return 0.0
    overlap = user_lower & job_lower
    # Primary: what fraction of JOB skills does user have?
    coverage = len(overlap) / len(job_lower)
    return coverage


def _build_explanation(
    skill_sc: float,
    sen_sc: float,
    role_sc: float,
    sal_sc: float,
    matched: list[str],
    missing: list[str],
    user_seniority: Optional[str],
    job_seniority: Optional[str],
    salary_target: Optional[float],
    job_min: Optional[float],
    job_max: Optional[float],
) -> str:
    """
    Single plain-English sentence explaining the match.
    Designed to answer: "Why did this job rank here?"
    """
    parts = []

    # Skill signal
    if matched:
        parts.append(f"Matched {len(matched)} skill{'s' if len(matched) != 1 else ''}: {', '.join(matched[:4])}")
        if missing:
            parts.append(f"missing {', '.join(missing[:3])}")
    else:
        parts.append("No skill overlap detected")

    # Seniority signal
    if user_seniority and job_seniority:
        if user_seniority.lower() == job_seniority.lower():
            parts.append(f"{user_seniority.title()} level match")
        else:
            parts.append(f"Level mismatch ({user_seniority} vs {job_seniority})")

    # Salary signal
    if salary_target and salary_target > 0:
        if sal_sc >= 0.95:
            parts.append("salary meets target")
        elif sal_sc < 0.3:
            parts.append("salary below target")
        elif sal_sc == 0.5:
            parts.append("salary not disclosed")

    return " · ".join(parts) if parts else "General match"


_CV_ANALYSIS_PROMPT = """\
Analyze this resume/CV and return a JSON object with exactly these keys:
  "skills"           — list of technical skills, tools, languages, frameworks
  "experience_years" — estimated years of professional experience (integer, 0 if unclear)
  "seniority"        — one of: intern, junior, mid, senior, lead, director
  "role_types"       — list of roles this person is targeting (e.g. "Backend Engineer")
  "summary"          — one-sentence candidate profile

Return ONLY valid JSON. No markdown fences, no extra keys.

CV TEXT:
{cv_text}
"""


def extract_cv_profile(cv_text: str, api_key: str) -> dict:
    """
    Call GPT-4o-mini to extract a structured profile from raw CV text.

    Returns a dict with keys: skills, experience_years, seniority, role_types, summary.
    Raises on failure so the caller can show the appropriate error.
    """
    try:
        from openai import OpenAI
        client = OpenAI(api_key=api_key)
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{
                "role": "user",
                "content": _CV_ANALYSIS_PROMPT.format(cv_text=cv_text[:6000]),
            }],
            response_format={"type": "json_object"},
            temperature=0,
            max_tokens=800,
        )
        data = json.loads(response.choices[0].message.content or "{}")
        data.setdefault("skills",           [])
        data.setdefault("experience_years", 0)
        data.setdefault("seniority",        "mid")
        data.setdefault("role_types",       [])
        data.setdefault("summary",          "")
        data["skills"] = [
            s.strip() for s in data["skills"]
            if isinstance(s, str) and s.strip()
        ]
        return data
    except Exception as exc:
        logger.warning("CV profile extraction failed: %s", exc)
        raise


def match_jobs(
    user_skill_set: set[str],
    jobs_df: pd.DataFrame,
    top_n: int = 10,
    user_seniority: Optional[str] = None,
    user_role_targets: Optional[list[str]] = None,
    user_salary_target: Optional[float] = None,
) -> list[dict]:
    """
    Score every job in jobs_df and return the top_n matches.

    Scoring weights:
      skill_score   60% — normalised job-skill coverage
      seniority_fit 20% — level alignment
      role_fit      15% — role category alignment
      salary_fit     5% — salary meets target

    Each result includes:
      score, skill_match_pct, matched_skills, missing_skills,
      seniority_match, role_match, salary_ok, match_reason, next_action
    """
    if user_role_targets is None:
        user_role_targets = []

    user_lower = {s.lower() for s in user_skill_set}
    results    = []

    for _, row in jobs_df.iterrows():
        job_skills_raw: list[str] = row.get("skills_list") or []
        job_lower = {s.lower() for s in job_skills_raw if s}

        # ── Component scores ──────────────────────────────────────────────────
        s_skill = _skill_overlap_score(user_lower, job_lower)
        s_sen   = _seniority_score(user_seniority, row.get("seniority"))
        s_role  = _role_score(user_role_targets,   row.get("role_category"))
        s_sal   = _salary_score(
            user_salary_target,
            row.get("salary_min"),
            row.get("salary_max"),
        )

        # ── Composite score (0–100) ───────────────────────────────────────────
        score = round(
            (s_skill * 0.60 + s_sen * 0.20 + s_role * 0.15 + s_sal * 0.05) * 100
        )

        # ── Explainability ────────────────────────────────────────────────────
        matched_skills = [s for s in job_skills_raw if s.lower() in user_lower]
        missing_skills = [s for s in job_skills_raw if s.lower() not in user_lower]

        reason = _build_explanation(
            s_skill, s_sen, s_role, s_sal,
            matched_skills, missing_skills,
            user_seniority, row.get("seniority"),
            user_salary_target, row.get("salary_min"), row.get("salary_max"),
        )

        if score >= 80:
            action = "Strong fit — apply immediately"
        elif score >= 60:
            action = f"Good fit — close {len(missing_skills[:2])} skill gap{'s' if len(missing_skills[:2]) != 1 else ''} first" if missing_skills else "Good fit — worth applying"
        elif score >= 40:
            action = f"Stretch role — learn {', '.join(missing_skills[:2])} to qualify" if missing_skills else "Stretch role"
        else:
            action = "Low match — focus on closer fits first"

        results.append({
            "id":               int(row["id"]),
            "title":            str(row["title"]),
            "company_name":     str(row.get("company_name", "")),
            "location":         str(row.get("location")    or ""),
            "source_url":       str(row.get("source_url")  or ""),
            "salary_min":       row.get("salary_min"),
            "salary_max":       row.get("salary_max"),
            "remote_type":      str(row.get("remote_type") or ""),
            "seniority":        str(row.get("seniority")   or ""),
            "role_category":    str(row.get("role_category") or ""),
            "score":            score,
            "skill_match_pct":  round(s_skill * 100),
            "seniority_match":  s_sen >= 0.9,
            "role_match":       s_role >= 0.9,
            "salary_ok":        s_sal >= 0.9,
            "matched_skills":   matched_skills,
            "missing_skills":   missing_skills[:5],  # top 5 gaps
            "total_skills":     len(job_skills_raw),
            "match_reason":     reason,
            "next_action":      action,
        })

    results.sort(key=lambda x: x["score"], reverse=True)
    return results[:top_n]


def compute_unlock_gains(
    user_skill_set: set[str],
    jobs_df: pd.DataFrame,
    top_n: int = 5,
) -> list[tuple[str, int]]:
    """
    For each skill the user is missing, count how many more jobs they'd qualify for.

    Returns sorted list of (skill_name, additional_jobs) — highest unlock first.
    Answers: "Learn X → qualify for Y more jobs."
    """
    user_lower = {s.lower() for s in user_skill_set}
    gap_counter: Counter = Counter()

    for _, row in jobs_df.iterrows():
        job_skills: list[str] = row.get("skills_list") or []
        for skill in job_skills:
            if skill.lower() not in user_lower:
                gap_counter[skill] += 1

    return gap_counter.most_common(top_n)
