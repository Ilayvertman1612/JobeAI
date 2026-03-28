"""
Career Coach analytics — CV parsing, job matching, and gap analysis.

All heavy logic lives here (pure functions, no Streamlit) so it can be
unit-tested without spinning up the dashboard or hitting the DB.
"""

import json
import logging
from collections import Counter

import pandas as pd

logger = logging.getLogger(__name__)

_CV_ANALYSIS_PROMPT = """\
Analyze this resume/CV and return a JSON object with exactly these keys:
  "skills"           — list of technical skills, tools, languages, frameworks
  "experience_years" — estimated years of professional experience (integer, 0 if unclear)
  "seniority"        — one of: junior, mid, senior, lead, director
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
    Returns an empty dict on failure.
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
        data.setdefault("skills", [])
        data.setdefault("experience_years", 0)
        data.setdefault("seniority", "mid")
        data.setdefault("role_types", [])
        data.setdefault("summary", "")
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
    top_n: int = 3,
) -> list[dict]:
    """
    Score each job in jobs_df against user_skill_set and return the top_n matches.

    Score = what % of the job's tagged skills the user already has.
    Jobs with no skill tags score 0 and sort to the bottom.

    Returns a list of dicts with keys:
        id, title, company_name, location, source_url,
        salary_min, salary_max, remote_type, match_pct, matched_skills, total_skills
    """
    user_lower = {s.lower() for s in user_skill_set}
    results = []

    for _, row in jobs_df.iterrows():
        job_skills: list[str] = row.get("skills_list") or []
        job_lower = {s.lower() for s in job_skills}

        if job_lower:
            overlap = user_lower & job_lower
            score = len(overlap) / len(job_lower)
            matched_names = [s for s in job_skills if s.lower() in user_lower]
        else:
            score = 0.0
            matched_names = []

        results.append({
            "id":             int(row["id"]),
            "title":          str(row["title"]),
            "company_name":   str(row["company_name"]),
            "location":       str(row.get("location") or ""),
            "source_url":     str(row.get("source_url") or ""),
            "salary_min":     row.get("salary_min"),
            "salary_max":     row.get("salary_max"),
            "remote_type":    str(row.get("remote_type") or ""),
            "match_pct":      round(score * 100),
            "matched_skills": matched_names,
            "total_skills":   len(job_skills),
        })

    results.sort(key=lambda x: x["match_pct"], reverse=True)
    return results[:top_n]


def compute_unlock_gains(
    user_skill_set: set[str],
    jobs_df: pd.DataFrame,
    top_n: int = 5,
) -> list[tuple[str, int]]:
    """
    For each skill the user is missing, count how many jobs require it.

    Returns a sorted list of (skill_name, job_count) tuples — highest count first.
    This tells the user: "Learn X to qualify for Y more jobs."
    """
    user_lower = {s.lower() for s in user_skill_set}
    gap_counter: Counter = Counter()

    for _, row in jobs_df.iterrows():
        job_skills: list[str] = row.get("skills_list") or []
        for skill in job_skills:
            if skill.lower() not in user_lower:
                gap_counter[skill] += 1

    return gap_counter.most_common(top_n)
