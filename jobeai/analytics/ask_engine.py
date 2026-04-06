"""
Ask JobeAI — intent-based Q&A engine.

Design rules:
  - ZERO hallucination: every answer is backed by a DB query result.
  - Intent detection uses regex — no LLM call required for routing.
  - Each intent maps to one or more functions in queries.py.
  - Returns a structured dict so the UI can render it any way it wants.

Response schema
---------------
{
  "headline":   str          — the short answer (bold line at the top)
  "evidence":   dict         — numeric backing: value, unit, context
  "detail":     str          — 1–3 sentences expanding the headline
  "follow_ups": list[str]    — 3 suggested follow-up questions
  "intent":     str          — detected intent label
  "chart_data": DataFrame|None — optional chart data
  "chart_type": str|None     — "bar" | "line" | "scatter" | "table"
  "chart_label": str|None    — axis / legend label hint
  "error":      str|None     — set only when we have no useful answer
}
"""

import re
import logging
from typing import Optional

import pandas as pd

from jobeai.analytics import queries

logger = logging.getLogger(__name__)


# ── Intent patterns ──────────────────────────────────────────────────────────
# Each entry: (intent_label, [regex patterns — any match wins])
_INTENT_PATTERNS: list[tuple[str, list[str]]] = [
    ("salary",    [r"salar", r"\bpay\b", r"earn", r"compen", r"wage", r"\bincome\b", r"how much"]),
    ("skills",    [r"\bskill", r"technolog", r"\blanguage", r"framework", r"what.?learn", r"which.?skill"]),
    ("trending",  [r"trend", r"rising", r"growing", r"velocity", r"hot skill", r"in.demand"]),
    ("companies", [r"compan", r"employer", r"who.?hir", r"which.?compan", r"top.?compan"]),
    ("remote",    [r"remote", r"work.?from.?home", r"hybrid", r"onsite", r"in.office"]),
    ("roles",     [r"\brole", r"job.?type", r"categor", r"position.?type", r"field"]),
    ("count",     [r"how many", r"\bcount\b", r"number of", r"total.?job", r"how many job"]),
    ("market",    [r"market", r"pulse", r"hiring.?trend", r"industri", r"landscape"]),
    ("advice",    [r"should i", r"recommend", r"worth learn", r"advice", r"what.?should"]),
]

# ── Seniority tokens ──────────────────────────────────────────────────────────
_SENIORITY_TOKENS = {
    "intern": ["intern"],
    "junior": ["junior", "entry", "associate"],
    "mid":    ["mid", "intermediate"],
    "senior": ["senior", "sr\\."],
    "lead":   ["lead", "tech lead"],
    "staff":  ["staff"],
    "principal": ["principal"],
    "director":  ["director"],
}

# ── Role category tokens ──────────────────────────────────────────────────────
_ROLE_TOKENS: dict[str, list[str]] = {
    "software_engineering": ["software", "backend", "frontend", "fullstack", "full.stack", "web dev", "engineer"],
    "data":     ["data scientist", "data analyst", "analytics", "bi ", "business intel"],
    "devops":   ["devops", "cloud", "infrastructure", "sre", "site reliability", "platform"],
    "ai_ml":    ["machine learning", "ml ", " ai ", "deep learning", "llm", "nlp"],
    "product":  ["product manager", "product owner", "pm "],
    "design":   ["design", "ux ", "ui "],
    "security": ["security", "cyber", "infosec", "penetration"],
}


def _detect_intent(question: str) -> str:
    """Return the best-matching intent label, or 'general' as fallback."""
    q = question.lower()
    for label, patterns in _INTENT_PATTERNS:
        if any(re.search(p, q) for p in patterns):
            return label
    return "general"


def _extract_seniority(question: str) -> Optional[str]:
    q = question.lower()
    for level, tokens in _SENIORITY_TOKENS.items():
        if any(re.search(t, q) for t in tokens):
            return level
    return None


def _extract_role(question: str) -> Optional[str]:
    q = question.lower()
    for role, tokens in _ROLE_TOKENS.items():
        if any(re.search(t, q) for t in tokens):
            return role
    return None


def _extract_skill(question: str) -> Optional[str]:
    """
    Extracts a specific skill name from the question by looking for known
    top skills. Returns the first match found, or None.
    """
    try:
        df = queries.get_top_skills(limit=100)
        q  = question.lower()
        for skill in df["skill"].tolist():
            if skill.lower() in q:
                return skill
    except Exception as exc:
        logger.debug("Could not extract skill from question: %s", exc)
    return None


def _fmt_salary(val) -> str:
    """Format a salary number as '$120k' style."""
    if val is None:
        return "N/A"
    try:
        n = float(val)
        if n >= 1_000:
            return f"${n / 1_000:.0f}k"
        return f"${n:,.0f}"
    except (TypeError, ValueError):
        return "N/A"


def _no_data(question: str, intent: str) -> dict:
    return {
        "headline":    "Not enough data yet",
        "evidence":    {},
        "detail":      "The database doesn't have enough records to answer this confidently. "
                       "Run the data pipeline to collect more jobs.",
        "follow_ups":  ["How many total jobs are indexed?",
                        "What are the top skills right now?",
                        "Which companies are hiring the most?"],
        "intent":      intent,
        "chart_data":  None,
        "chart_type":  None,
        "chart_label": None,
        "error":       None,
    }


# ── Intent handlers ──────────────────────────────────────────────────────────

def _handle_salary(question: str) -> dict:
    seniority = _extract_seniority(question)
    role      = _extract_role(question)
    skill     = _extract_skill(question)

    # Skill-specific salary
    if skill:
        try:
            impact = queries.get_skill_salary_impact(limit=100)
            match  = next((r for r in impact if r["skill"].lower() == skill.lower()), None)
            if match:
                avg = float(match["avg_salary"])
                cnt = int(match["job_count"])
                return {
                    "headline":    f"{skill} commands an average salary of {_fmt_salary(avg)}",
                    "evidence":    {"value": avg, "unit": "USD/yr", "sample": cnt},
                    "detail":      (
                        f"Based on {cnt} job postings that list {skill} as a required skill, "
                        f"the average midpoint salary is {_fmt_salary(avg)}. "
                        "Only jobs with both salary_min and salary_max are included."
                    ),
                    "follow_ups":  [
                        f"How in-demand is {skill} compared to other skills?",
                        f"Which companies pay the most for {skill}?",
                        "What's the salary difference between senior and junior roles?",
                    ],
                    "intent":      "salary",
                    "chart_data":  None,
                    "chart_type":  None,
                    "chart_label": None,
                    "error":       None,
                }
        except Exception as exc:
            logger.warning("Skill salary lookup failed: %s", exc)

    # Seniority-specific salary
    if seniority:
        try:
            df = queries.get_salary_by_seniority()
            row = df[df["seniority"].str.lower() == seniority] if not df.empty else pd.DataFrame()
            if not row.empty:
                r = row.iloc[0]
                return {
                    "headline":    f"{seniority.title()} engineers earn a median of {_fmt_salary(r['median_sal'])}",
                    "evidence":    {
                        "median": float(r["median_sal"]),
                        "avg":    float(r["avg_sal"]),
                        "min":    float(r["min_sal"]),
                        "max":    float(r["max_sal"]),
                        "sample": int(r["job_count"]),
                    },
                    "detail":      (
                        f"Across {int(r['job_count'])} {seniority} postings with disclosed salaries, "
                        f"the median is {_fmt_salary(r['median_sal'])} and average is {_fmt_salary(r['avg_sal'])}. "
                        f"Range: {_fmt_salary(r['min_sal'])} – {_fmt_salary(r['max_sal'])}."
                    ),
                    "follow_ups":  [
                        "How does mid-level salary compare to senior?",
                        f"What skills should a {seniority} learn to earn more?",
                        "Which roles pay the most at this level?",
                    ],
                    "intent":      "salary",
                    "chart_data":  df,
                    "chart_type":  "bar",
                    "chart_label": "median_sal",
                    "error":       None,
                }
        except Exception as exc:
            logger.warning("Seniority salary lookup failed: %s", exc)

    # Role-specific salary
    if role:
        try:
            df = queries.salary_by_category()
            row = df[df["role_category"] == role] if not df.empty else pd.DataFrame()
            if not row.empty:
                r = row.iloc[0]
                return {
                    "headline":    f"{role.replace('_', ' ').title()} roles pay an average of {_fmt_salary(r['avg_mid'])}",
                    "evidence":    {
                        "avg_mid": float(r["avg_mid"]),
                        "avg_min": float(r["avg_min"]),
                        "avg_max": float(r["avg_max"]),
                        "sample":  int(r["postings"]),
                    },
                    "detail":      (
                        f"Based on {int(r['postings'])} {role.replace('_', ' ')} postings with salary data, "
                        f"average compensation ranges from {_fmt_salary(r['avg_min'])} to {_fmt_salary(r['avg_max'])} "
                        f"(midpoint: {_fmt_salary(r['avg_mid'])})."
                    ),
                    "follow_ups":  [
                        f"What skills pay the most in {role.replace('_', ' ')}?",
                        f"Which companies are hiring the most {role.replace('_', ' ')} engineers?",
                        "How does this compare to other roles?",
                    ],
                    "intent":      "salary",
                    "chart_data":  df,
                    "chart_type":  "bar",
                    "chart_label": "avg_mid",
                    "error":       None,
                }
        except Exception as exc:
            logger.warning("Role salary lookup failed: %s", exc)

    # General salary overview
    try:
        h = queries.hero_stats()
        by_sen = queries.get_salary_by_seniority()
        if not h:
            return _no_data(question, "salary")
        median = h.get("median_salary") or h.get("avg_salary")
        avg    = h.get("avg_salary")
        return {
            "headline":    f"Median tech salary is {_fmt_salary(median)} (avg {_fmt_salary(avg)})",
            "evidence":    {"median": float(median or 0), "avg": float(avg or 0)},
            "detail":      (
                "These figures cover all jobs in the database where both salary_min "
                "and salary_max are disclosed and pass the data quality filter ($1k–$1M). "
                "Salary varies significantly by seniority, role, and company."
            ),
            "follow_ups":  [
                "What do senior engineers earn?",
                "Which skill commands the highest salary?",
                "How does data engineering pay compare to software engineering?",
            ],
            "intent":      "salary",
            "chart_data":  by_sen if not by_sen.empty else None,
            "chart_type":  "bar" if not by_sen.empty else None,
            "chart_label": "median_sal",
            "error":       None,
        }
    except Exception as exc:
        logger.warning("General salary lookup failed: %s", exc)
        return _no_data(question, "salary")


def _handle_skills(question: str) -> dict:
    role = _extract_role(question)
    try:
        df = queries.top_skills_for_role(role or "all", limit=20)
        if df.empty:
            return _no_data(question, "skills")
        top = df.iloc[0]
        top_name  = str(top["skill"])
        top_count = int(top["job_count"])
        context   = f"for {role.replace('_', ' ')} roles" if role else "across all jobs"

        return {
            "headline":    f"{top_name} is the #1 most demanded skill {context} ({top_count:,} jobs)",
            "evidence":    {
                "top_skill":    top_name,
                "job_count":    top_count,
                "skills_shown": len(df),
            },
            "detail":      (
                f"The top 5 skills {context}: "
                + ", ".join(f"{r['skill']} ({r['job_count']:,})" for _, r in df.head(5).iterrows())
                + ". Counts reflect how many distinct job postings list each skill."
            ),
            "follow_ups":  [
                f"What salary does {top_name} command?",
                f"Which companies need {top_name} the most?",
                "What skills are growing fastest right now?",
            ],
            "intent":      "skills",
            "chart_data":  df,
            "chart_type":  "bar",
            "chart_label": "job_count",
            "error":       None,
        }
    except Exception as exc:
        logger.warning("Skills lookup failed: %s", exc)
        return _no_data(question, "skills")


def _handle_trending(question: str) -> dict:
    try:
        df = queries.skill_velocity(days=30, limit=15)
        if df.empty:
            return _no_data(question, "trending")
        rising = df[df["velocity_pct"] > 0].head(5)
        top    = rising.iloc[0] if not rising.empty else df.iloc[0]
        pct    = int(top["velocity_pct"])
        skill  = str(top["skill"])
        return {
            "headline":    f"{skill} is the fastest-growing skill (+{pct}% in 30 days)",
            "evidence":    {
                "skill":          skill,
                "velocity_pct":   pct,
                "recent_count":   int(top["recent_count"]),
                "baseline_count": int(top["baseline_count"]),
            },
            "detail":      (
                f"{skill} appeared in {int(top['recent_count'])} jobs in the last 15 days "
                f"vs {int(top['baseline_count'])} in the prior 15 days (+{pct}%). "
                "Skill velocity compares recent vs baseline job posting mentions, "
                "so only skills with ≥5 recent mentions are included."
            ),
            "follow_ups":  [
                f"What salary does {skill} command?",
                "What are the top skills overall, not just trending?",
                "Which roles are growing fastest?",
            ],
            "intent":      "trending",
            "chart_data":  df,
            "chart_type":  "bar",
            "chart_label": "velocity_pct",
            "error":       None,
        }
    except Exception as exc:
        logger.warning("Trending skills lookup failed: %s", exc)
        return _no_data(question, "trending")


def _handle_companies(question: str) -> dict:
    role = _extract_role(question)
    try:
        df = queries.company_details(limit=15)
        if df.empty:
            return _no_data(question, "companies")
        top   = df.iloc[0]
        name  = str(top["name"])
        count = int(top["job_count"])
        return {
            "headline":    f"{name} is hiring the most — {count:,} active job listings",
            "evidence":    {
                "top_company": name,
                "job_count":   count,
                "companies_shown": len(df),
            },
            "detail":      (
                f"Top 5 hiring companies: "
                + ", ".join(f"{r['name']} ({r['job_count']:,})" for _, r in df.head(5).iterrows())
                + ". Job counts reflect all jobs currently indexed, not just this week."
            ),
            "follow_ups":  [
                f"What skills does {name} look for?",
                f"What do {name} jobs pay?",
                "Which companies offer the most remote jobs?",
            ],
            "intent":      "companies",
            "chart_data":  df,
            "chart_type":  "bar",
            "chart_label": "job_count",
            "error":       None,
        }
    except Exception as exc:
        logger.warning("Companies lookup failed: %s", exc)
        return _no_data(question, "companies")


def _handle_remote(question: str) -> dict:
    try:
        df  = queries.remote_breakdown()
        tot = int(df["count"].sum()) if not df.empty else 0
        if tot == 0:
            return _no_data(question, "remote")
        rem_row = df[df["remote_type"] == "remote"]
        rem_cnt = int(rem_row["count"].iloc[0]) if not rem_row.empty else 0
        rem_pct = round(rem_cnt * 100 / tot) if tot > 0 else 0
        return {
            "headline":    f"{rem_pct}% of indexed jobs are fully remote ({rem_cnt:,} jobs)",
            "evidence":    {
                "remote_count": rem_cnt,
                "remote_pct":   rem_pct,
                "total_jobs":   tot,
            },
            "detail":      (
                "Breakdown: "
                + ", ".join(f"{r['remote_type']} ({r['count']:,})" for _, r in df.iterrows())
                + ". Jobs are classified by the 'remote_type' field set during ingestion or AI extraction."
            ),
            "follow_ups":  [
                "Which companies offer the most remote jobs?",
                "Do remote jobs pay more than onsite?",
                "What remote jobs are available for senior engineers?",
            ],
            "intent":      "remote",
            "chart_data":  df,
            "chart_type":  "bar",
            "chart_label": "count",
            "error":       None,
        }
    except Exception as exc:
        logger.warning("Remote breakdown lookup failed: %s", exc)
        return _no_data(question, "remote")


def _handle_roles(question: str) -> dict:
    try:
        df = queries.get_role_breakdown()
        if df.empty:
            # fallback to title-based
            df = queries.role_category_breakdown()
        if df.empty:
            return _no_data(question, "roles")
        top   = df.iloc[0]
        role  = str(top["role_category"]).replace("_", " ").title()
        count = int(top["count"])
        return {
            "headline":    f"{role} is the most-hired category with {count:,} open positions",
            "evidence":    {
                "top_role":  top["role_category"],
                "count":     count,
                "roles_shown": len(df),
            },
            "detail":      (
                "Role distribution: "
                + ", ".join(
                    f"{r['role_category'].replace('_',' ').title()} ({r['count']:,})"
                    for _, r in df.head(5).iterrows()
                )
                + ". Categories are set by AI extraction; unclassified jobs are excluded."
            ),
            "follow_ups":  [
                f"What does a {role} engineer earn?",
                f"What skills are needed for {role}?",
                "Which role has the fastest hiring growth?",
            ],
            "intent":      "roles",
            "chart_data":  df,
            "chart_type":  "bar",
            "chart_label": "count",
            "error":       None,
        }
    except Exception as exc:
        logger.warning("Roles lookup failed: %s", exc)
        return _no_data(question, "roles")


def _handle_count(question: str) -> dict:
    try:
        m = queries.overview_metrics()
        if not m:
            return _no_data(question, "count")
        total = int(m.get("total_jobs", 0))
        us    = int(m.get("us_jobs",    0))
        uk    = int(m.get("uk_jobs",    0))
        remote = int(m.get("remote_jobs", 0))
        with_sal = int(m.get("jobs_with_salary", 0))
        return {
            "headline":    f"{total:,} jobs indexed right now",
            "evidence":    {
                "total_jobs":      total,
                "us_jobs":         us,
                "uk_jobs":         uk,
                "remote_jobs":     remote,
                "with_salary":     with_sal,
                "salary_pct":      round(with_sal * 100 / total) if total > 0 else 0,
            },
            "detail":      (
                f"The database contains {total:,} jobs across all sources. "
                f"{us:,} are in the US, {uk:,} in the UK, and {remote:,} are fully remote. "
                f"{with_sal:,} ({round(with_sal*100/total) if total else 0}%) have disclosed salary information."
            ),
            "follow_ups":  [
                "How many new jobs were added this week?",
                "Which source has the most jobs?",
                "What percentage of jobs list a salary?",
            ],
            "intent":      "count",
            "chart_data":  None,
            "chart_type":  None,
            "chart_label": None,
            "error":       None,
        }
    except Exception as exc:
        logger.warning("Count lookup failed: %s", exc)
        return _no_data(question, "count")


def _handle_market(question: str) -> dict:
    try:
        pulse  = queries.market_change_summary(days=14)
        weekly = queries.hiring_by_week(weeks=8)
        if not pulse:
            return _no_data(question, "market")
        new_j   = int(pulse.get("new_jobs",       0) or 0)
        delta   = int(pulse.get("jobs_delta_pct", 0) or 0)
        rem_pct = float(pulse.get("remote_pct_recent", 0) or 0)
        top_skill = pulse.get("top_new_skill") or "unknown"
        direction = "up" if delta > 0 else ("flat" if delta == 0 else "down")
        arrow     = "↑" if delta > 0 else ("→" if delta == 0 else "↓")
        return {
            "headline":    f"Hiring is {direction} {arrow}{abs(delta)}% vs last fortnight — {new_j:,} new jobs",
            "evidence":    {
                "new_jobs":         new_j,
                "delta_pct":        delta,
                "remote_pct":       rem_pct,
                "top_new_skill":    top_skill,
                "new_companies":    int(pulse.get("new_companies", 0) or 0),
            },
            "detail":      (
                f"{new_j:,} jobs were added in the last 14 days — "
                f"{arrow}{abs(delta)}% compared to the prior 14-day period. "
                f"{rem_pct:.0f}% of new postings are remote. "
                f"Most-mentioned skill in new listings: {top_skill}."
            ),
            "follow_ups":  [
                f"What roles are driving the growth?",
                f"Is {top_skill} demand growing or just steady?",
                "Which companies added the most jobs this week?",
            ],
            "intent":      "market",
            "chart_data":  weekly if not weekly.empty else None,
            "chart_type":  "line" if not weekly.empty else None,
            "chart_label": "jobs_posted",
            "error":       None,
        }
    except Exception as exc:
        logger.warning("Market pulse lookup failed: %s", exc)
        return _no_data(question, "market")


def _handle_advice(question: str) -> dict:
    skill = _extract_skill(question)
    role  = _extract_role(question)
    try:
        velocity = queries.skill_velocity(days=30, limit=50)
        impact   = queries.get_skill_salary_impact(limit=50)
        impact_map = {r["skill"].lower(): float(r["avg_salary"]) for r in impact}

        if skill:
            vel_row = velocity[velocity["skill"].str.lower() == skill.lower()] if not velocity.empty else pd.DataFrame()
            vel_pct = int(vel_row["velocity_pct"].iloc[0]) if not vel_row.empty else 0
            avg_sal = impact_map.get(skill.lower())
            verdict = "Yes, worth it" if (vel_pct >= 0 and avg_sal and avg_sal > 100_000) else \
                      ("Growing fast — good time to learn" if vel_pct > 20 else \
                      ("Declining in demand — consider alternatives" if vel_pct < -20 else "Steady demand"))
            return {
                "headline":    f"{skill}: {verdict}",
                "evidence":    {
                    "skill":        skill,
                    "velocity_pct": vel_pct,
                    "avg_salary":   avg_sal,
                },
                "detail":      (
                    f"{skill} demand is {'+' if vel_pct >= 0 else ''}{vel_pct}% over the last 30 days. "
                    + (f"Jobs listing {skill} pay an average of {_fmt_salary(avg_sal)}. " if avg_sal else "Salary data is limited for this skill. ")
                    + ("This is a high-value, growing skill worth prioritising." if vel_pct >= 0 and avg_sal and avg_sal > 100_000
                       else "Weigh this against your existing skill set before investing time.")
                ),
                "follow_ups":  [
                    f"What other skills pair well with {skill}?",
                    f"Which roles hire for {skill}?",
                    "What are the top 5 fastest-growing skills right now?",
                ],
                "intent":      "advice",
                "chart_data":  None,
                "chart_type":  None,
                "chart_label": None,
                "error":       None,
            }

        # Generic advice — top skills by salary × velocity
        if not velocity.empty and impact_map:
            vel_df = velocity[velocity["velocity_pct"] > 0].copy()
            vel_df["avg_salary"] = vel_df["skill"].str.lower().map(impact_map)
            vel_df = vel_df.dropna(subset=["avg_salary"])
            vel_df["score"] = vel_df["velocity_pct"] * vel_df["avg_salary"] / 1_000
            top = vel_df.sort_values("score", ascending=False).head(5)
            if not top.empty:
                best = top.iloc[0]
                return {
                    "headline":    f"Learn {best['skill']} — growing +{int(best['velocity_pct'])}% and pays {_fmt_salary(best['avg_salary'])}",
                    "evidence":    {
                        "top_skill":    best["skill"],
                        "velocity_pct": int(best["velocity_pct"]),
                        "avg_salary":   float(best["avg_salary"]),
                    },
                    "detail":      (
                        "Skills ranked by (velocity × salary value): "
                        + ", ".join(
                            f"{r['skill']} (+{int(r['velocity_pct'])}%, {_fmt_salary(r['avg_salary'])})"
                            for _, r in top.iterrows()
                        )
                        + ". This composite ranks skills that are both in-demand now AND command high pay."
                    ),
                    "follow_ups":  [
                        f"What roles hire for {best['skill']}?",
                        "What are the fastest-growing skills regardless of salary?",
                        "What skills should a senior engineer add to stay competitive?",
                    ],
                    "intent":      "advice",
                    "chart_data":  top[["skill", "velocity_pct", "avg_salary"]].reset_index(drop=True),
                    "chart_type":  "scatter",
                    "chart_label": "skill",
                    "error":       None,
                }
    except Exception as exc:
        logger.warning("Advice lookup failed: %s", exc)

    return _no_data(question, "advice")


def _handle_general(question: str) -> dict:
    """Fallback — return a high-level market summary."""
    try:
        m   = queries.overview_metrics()
        h   = queries.hero_stats()
        top = queries.get_top_skills(limit=5)
        total     = int(m.get("total_jobs",    0) or 0) if m else 0
        companies = int(m.get("total_companies", 0) or 0) if m else 0
        median    = h.get("median_salary") if h else None
        top_skill = str(top.iloc[0]["skill"]) if not top.empty else "unknown"
        return {
            "headline":    f"JobeAI has {total:,} jobs across {companies:,} companies indexed",
            "evidence":    {
                "total_jobs":   total,
                "companies":    companies,
                "median_salary": float(median or 0),
                "top_skill":    top_skill,
            },
            "detail":      (
                f"Ask me anything about the job market. For example: "
                "what's the average salary for a senior engineer? "
                "Which skills are trending? Who's hiring the most? "
                "Should I learn Rust or Go?"
            ),
            "follow_ups":  [
                "What's the median salary for software engineers?",
                "Which skills are growing fastest?",
                "Who are the top hiring companies right now?",
            ],
            "intent":      "general",
            "chart_data":  top if not top.empty else None,
            "chart_type":  "bar" if not top.empty else None,
            "chart_label": "job_count",
            "error":       None,
        }
    except Exception as exc:
        logger.warning("General handler failed: %s", exc)
        return _no_data(question, "general")


# ── Intent router ─────────────────────────────────────────────────────────────

_HANDLERS = {
    "salary":    _handle_salary,
    "skills":    _handle_skills,
    "trending":  _handle_trending,
    "companies": _handle_companies,
    "remote":    _handle_remote,
    "roles":     _handle_roles,
    "count":     _handle_count,
    "market":    _handle_market,
    "advice":    _handle_advice,
    "general":   _handle_general,
}


def answer(question: str) -> dict:
    """
    Main entry point.  Call this from the dashboard with a raw user question.

    Returns a structured response dict — see module docstring for schema.
    """
    if not question or not question.strip():
        return _no_data("", "general")

    intent  = _detect_intent(question.strip())
    handler = _HANDLERS.get(intent, _handle_general)
    try:
        result = handler(question)
    except Exception as exc:
        logger.exception("Unhandled error in ask_engine for intent=%s: %s", intent, exc)
        result = _no_data(question, intent)
        result["error"] = str(exc)
    return result
