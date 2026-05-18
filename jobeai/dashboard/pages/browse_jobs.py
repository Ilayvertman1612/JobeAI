"""
Browse Jobs — Complete Redesign.

Goal: Every user visiting this page has ONE mission —
"Find a job I should apply to RIGHT NOW."

Every design decision serves that goal.
All filtering is server-side PostgreSQL. Zero raw HTML. Every data point visible.
"""

import math
from collections import defaultdict
from datetime import datetime, timezone

import pandas as pd
import streamlit as st
from markupsafe import escape

from jobeai.db.session import get_session
from jobeai.analytics.queries import available_countries, search_stats
from jobeai.dashboard.utils import strip_html, get_flag
from jobeai.dashboard.theme import (
    BORDER, CARD, CYAN, GREEN, INDIGO,
    PALETTE, TEXT_MUTED, TEXT_PRIMARY, TEXT_SECONDARY,
    page_header,
)
from sqlalchemy import text

PAGE_SIZE = 20

# ── Filter state defaults ─────────────────────────────────────────────────────
_DEFAULTS: dict = {
    "browse_q":         "",
    "browse_role":      "All Roles",
    "browse_country":   "All Countries",
    "browse_remote":    "Any Type",
    "browse_seniority": "Any Level",
    "browse_salary":    "Any Salary",
    "browse_sort":      "Newest first",
    "browse_page":      1,
}


def _init_state() -> None:
    for k, v in _DEFAULTS.items():
        if k not in st.session_state:
            st.session_state[k] = v


def _clear_filters() -> None:
    for k, v in _DEFAULTS.items():
        st.session_state[k] = v
    st.session_state.pop("_filter_sig", None)


def _s(val, fallback: str = "") -> str:
    if val is None:
        return fallback
    try:
        if pd.isna(val):
            return fallback
    except (TypeError, ValueError):
        pass
    return str(val).strip()


# ── Server-side SQL query with skills ────────────────────────────────────────

@st.cache_data(ttl=60)
def load_jobs_page(
    search: str,
    role: str,
    country: str,
    remote: str,
    seniority: str,
    salary: str,
    sort_by: str,
    page: int,
    page_size: int = PAGE_SIZE,
) -> dict:
    """Server-side filtered query. Returns jobs with skills, total, pages."""
    conditions = ["1=1"]
    params: dict = {}

    if search and search.strip():
        conditions.append(
            "(LOWER(c.name) LIKE LOWER(:q_any) "
            "OR LOWER(j.title) LIKE LOWER(:q_any) "
            "OR LOWER(j.description) LIKE LOWER(:q_any))"
        )
        params["q"] = search.strip()
        params["q_start"] = f"{search.strip()}%"
        params["q_any"] = f"%{search.strip()}%"

    # Role → role_category
    _role_map = {
        "Software Engineering": "software_engineering",
        "Data / Analytics":     "data",
        "DevOps / Platform":    "devops",
        "AI / ML":              "ai_ml",
        "Product":              "product",
        "Design / UX":          "design",
        "Security":             "security",
    }
    if role and role not in ("All Roles", "", None):
        mapped = _role_map.get(role)
        if mapped:
            conditions.append("j.role_category = :role")
            params["role"] = mapped

    if country and country not in ("All Countries", "", None):
        if country == "Remote":
            conditions.append("j.remote_type = 'remote'")
        else:
            conditions.append("c.country = :country")
            params["country"] = country

    _remote_map = {"Remote": "remote", "Hybrid": "hybrid", "On-site": "onsite"}
    if remote and remote not in ("Any Type", "", None):
        mapped = _remote_map.get(remote)
        if mapped:
            conditions.append("j.remote_type = :remote")
            params["remote"] = mapped

    if seniority and seniority not in ("Any Level", "", None):
        conditions.append("j.seniority ILIKE :seniority")
        params["seniority"] = seniority.lower()

    _sal_map = {
        "$50k+":  50000,  "$80k+":  80000,
        "$100k+": 100000, "$120k+": 120000,
        "$150k+": 150000,
    }
    if salary and salary not in ("Any Salary", "", None):
        sal_min = _sal_map.get(salary)
        if sal_min:
            conditions.append("j.salary_min >= :sal_min")
            params["sal_min"] = sal_min

    _order_map = {
        "Newest first":      "j.id DESC",
        "Salary: High→Low":  "COALESCE(j.salary_max, j.salary_min) DESC NULLS LAST",
        "Salary: Low→High":  "COALESCE(j.salary_min, j.salary_max) ASC NULLS LAST",
    }
    order = _order_map.get(sort_by, "j.id DESC")

    # Relevance scoring for search queries
    relevance_col = ""
    if search and search.strip():
        relevance_col = """,
            CASE
                WHEN LOWER(c.name) = LOWER(:q) THEN 100
                WHEN LOWER(c.name) LIKE LOWER(:q_start) THEN 90
                WHEN LOWER(c.name) LIKE LOWER(:q_any) THEN 80
                WHEN LOWER(j.title) = LOWER(:q) THEN 70
                WHEN LOWER(j.title) LIKE LOWER(:q_start) THEN 60
                WHEN LOWER(j.title) LIKE LOWER(:q_any) THEN 50
                WHEN LOWER(j.description) LIKE LOWER(:q_any) THEN 10
                ELSE 0
            END AS relevance_score"""
        order = f"relevance_score DESC, {order}"

    where = " AND ".join(conditions)

    with get_session() as s:
        # Total count
        total = int(s.execute(text(f"""
            SELECT COUNT(*) FROM jobs j
            JOIN companies c ON j.company_id = c.id
            WHERE {where}
        """), params).scalar() or 0)

        # Page of jobs
        page_params = dict(params)
        page_params["limit"]  = page_size
        page_params["offset"] = (max(page, 1) - 1) * page_size

        rows = s.execute(text(f"""
            SELECT
                j.id,
                j.title,
                c.name              AS company,
                j.location,
                c.country,
                j.salary_min,
                j.salary_max,
                j.remote_type,
                j.seniority,
                j.role_category,
                j.source,
                j.source_url,
                j.extraction_status,
                j.collected_at AS scraped_at,
                LEFT(j.description, 400) AS description{relevance_col}
            FROM jobs j
            JOIN companies c ON j.company_id = c.id
            WHERE {where}
            ORDER BY {order}
            LIMIT :limit OFFSET :offset
        """), page_params).fetchall()

        # Fetch skills via job_skills junction (more reliable than extracted_skills JSON)
        skills_map: dict[int, list[str]] = defaultdict(list)
        if rows:
            job_ids = [r.id for r in rows]
            skill_rows = s.execute(text("""
                SELECT js.job_id, s.name
                FROM job_skills js
                JOIN skills s ON s.id = js.skill_id
                WHERE js.job_id = ANY(:ids)
                ORDER BY js.job_id, s.name
            """), {"ids": job_ids}).fetchall()
            for sr in skill_rows:
                skills_map[sr.job_id].append(sr.name)

        jobs = []
        for r in rows:
            d = dict(r._mapping)
            d["skills"]      = skills_map.get(r.id, [])
            d["description"] = strip_html(d.get("description") or "", 160)
            jobs.append(d)

    return {
        "jobs":  jobs,
        "total": total,
        "pages": max(1, math.ceil(total / page_size)),
    }


# ── Time-ago helper ───────────────────────────────────────────────────────────

def _time_ago(scraped) -> tuple[str, str]:
    if not scraped:
        return "", TEXT_MUTED
    try:
        if isinstance(scraped, str):
            dt = datetime.fromisoformat(scraped.replace("Z", "+00:00"))
        else:
            dt = scraped
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        diff = datetime.now(timezone.utc) - dt
        d, h = diff.days, diff.seconds // 3600
        if d == 0 and h < 2:
            return "🟢 Just posted", "#1D6B48"
        if d == 0:
            return f"🟢 {h}h ago", "#1D6B48"
        if d <= 3:
            return f"🟡 {d}d ago", "#B45309"
        if d <= 7:
            return f"{d}d ago", "#78716C"
        return f"{d}d ago", "#A8A29E"
    except Exception:
        return "", TEXT_MUTED


# ── Color maps ────────────────────────────────────────────────────────────────

_CIRCLE_COLORS = [
    ("#1E40AF", "rgba(200,16,46,0.08)"),
    ("#1D6B48", "rgba(29,107,72,0.10)"),
    ("#B45309", "rgba(180,83,9,0.10)"),
    ("#C8102E", "rgba(239,68,68,0.12)"),
    ("#6D28D9", "rgba(109,40,217,0.12)"),
    ("#0C7AB0", "rgba(12,122,176,0.10)"),
    ("#f97316", "rgba(249,115,22,0.12)"),
    ("#ec4899", "rgba(236,72,153,0.12)"),
]

_SENIORITY_COLORS = {
    "junior":    ("#1D6B48", "rgba(29,107,72,0.08)"),
    "mid":       ("#1E40AF", "rgba(30,64,175,0.08)"),
    "senior":    ("#B45309", "rgba(180,83,9,0.08)"),
    "lead":      ("#f97316", "rgba(249,115,22,0.10)"),
    "staff":     ("#6D28D9", "rgba(109,40,217,0.10)"),
    "principal": ("#ec4899", "rgba(236,72,153,0.10)"),
}

_REMOTE_COLORS = {
    "remote":  ("#1D6B48", "rgba(29,107,72,0.07)", "Remote"),
    "hybrid":  ("#B45309", "rgba(180,83,9,0.07)",  "Hybrid"),
    "onsite":  ("#78716C", "rgba(139,148,158,0.08)", "On-site"),
    "on-site": ("#78716C", "rgba(139,148,158,0.08)", "On-site"),
}


def job_quality_score(job: dict) -> int:
    """Calculate a quality signal score 0-100 for a job listing.

    Scoring:
      +40  salary disclosed (salary_min or salary_max > 0)
      +30  AI-analyzed (extraction_status == 'done')
      +20  posted within last 7 days
      +10  5+ skills extracted
    """
    score = 0

    # +40: salary disclosed
    s_min = job.get("salary_min")
    s_max = job.get("salary_max")
    try:
        has_salary = (
            (s_min is not None and not pd.isna(s_min) and float(s_min) > 0) or
            (s_max is not None and not pd.isna(s_max) and float(s_max) > 0)
        )
    except (TypeError, ValueError):
        has_salary = False
    if has_salary:
        score += 40

    # +30: AI-analyzed
    if _s(job.get("extraction_status")).lower() == "done":
        score += 30

    # +20: posted within last 7 days
    scraped = job.get("scraped_at") or job.get("collected_at")
    if scraped:
        try:
            if isinstance(scraped, str):
                dt = datetime.fromisoformat(scraped.replace("Z", "+00:00"))
            else:
                dt = scraped
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            if (datetime.now(timezone.utc) - dt).days <= 7:
                score += 20
        except Exception:
            pass

    # +10: 5+ skills extracted
    skills = job.get("skills") or []
    if isinstance(skills, list) and len(skills) >= 5:
        score += 10

    return min(score, 100)


def _quality_tier(score: int) -> str:
    """Return CSS tier class name based on quality score."""
    if score >= 80:
        return "strong"
    if score >= 50:
        return "good"
    return "partial"


def render_job_card(job: dict) -> str:
    """Render a job card with quality signal tier treatment."""

    # ── Quality score + tier ──────────────────────────────────────────────────
    score = job_quality_score(job)
    tier  = _quality_tier(score)

    # Quality tag HTML (only for strong and partial)
    if tier == "strong":
        quality_tag = '<span class="jc-qtag jc-qtag-strong">&#10022; Complete</span>'
    elif tier == "partial":
        quality_tag = '<span class="jc-qtag jc-qtag-partial">Limited data</span>'
    else:
        quality_tag = ""

    # ── Company circle ────────────────────────────────────────────────────────
    company = escape(_s(job.get("company") or job.get("company_name"), "?"))
    initial = str(company)[0].upper() if company else "?"
    ci      = ord(initial) % 8
    fg, bg  = _CIRCLE_COLORS[ci]

    # ── Title + URL ───────────────────────────────────────────────────────────
    title = escape(_s(job.get("title"), "Untitled"))
    url   = escape(_s(job.get("source_url") or job.get("url"), "#"))

    # ── Seniority badge ───────────────────────────────────────────────────────
    sen = _s(job.get("seniority") or job.get("seniority_level")).lower().strip()
    if sen and sen in _SENIORITY_COLORS:
        s_fg, s_bg = _SENIORITY_COLORS[sen]
        sen_badge = (
            f'<span class="jc-badge" style="color:{s_fg};background:{s_bg};'
            f'border-color:{s_fg}44;">{sen.title()}</span>'
        )
    else:
        sen_badge = ""

    # ── AI badge ──────────────────────────────────────────────────────────────
    is_ai    = _s(job.get("extraction_status")).lower() == "done"
    ai_badge = (
        '<span class="jc-ai-badge">&#10022; AI</span>'
    ) if is_ai else ""

    # ── Location + flag ───────────────────────────────────────────────────────
    country  = _s(job.get("country"))
    location = _s(job.get("location"))
    flag     = get_flag(country) if country else ""
    if flag and country:
        loc_html = (
            f'<span class="jc-dot"></span>'
            f'<span>{flag}&nbsp;{escape(country)}</span>'
        )
    elif location:
        loc_html = (
            f'<span class="jc-dot"></span>'
            f'<span>{escape(location[:30])}</span>'
        )
    else:
        loc_html = ""

    # ── Time ago ──────────────────────────────────────────────────────────────
    t_label, t_color = _time_ago(job.get("scraped_at") or job.get("collected_at"))
    time_html = (
        f'<span class="jc-dot"></span>'
        f'<span class="jc-time" style="color:{t_color};">{t_label}</span>'
    ) if t_label else ""

    # ── Salary ────────────────────────────────────────────────────────────────
    s_min, s_max = job.get("salary_min"), job.get("salary_max")
    try:
        has_min = s_min is not None and not pd.isna(s_min) and float(s_min) > 0
        has_max = s_max is not None and not pd.isna(s_max) and float(s_max) > 0
    except (TypeError, ValueError):
        has_min = has_max = False

    if has_min and has_max:
        sal_val = (
            f'<span class="jc-salary" style="color:#1D6B48;">'
            f'${int(float(s_min))//1000}k&nbsp;&ndash;&nbsp;${int(float(s_max))//1000}k</span>'
        )
        sal_icon = "&#x1F4B0;"
    elif has_min:
        sal_val  = f'<span class="jc-salary" style="color:#1D6B48;">${int(float(s_min))//1000}k+</span>'
        sal_icon = "&#x1F4B0;"
    else:
        sal_val  = '<span class="jc-salary" style="color:#D5CFC5;font-weight:400;">Not disclosed</span>'
        sal_icon = ""

    salary_html = (
        f'<span class="jc-salary-wrap">'
        f'<span class="jc-sal-icon">{sal_icon}</span>'
        f'{sal_val}'
        f'</span>'
    )

    # ── Remote badge ─────────────────────────────────────────────────────────
    rem = _s(job.get("remote_type")).lower().strip()
    if rem in _REMOTE_COLORS:
        r_fg, r_bg, r_label = _REMOTE_COLORS[rem]
        remote_badge = (
            f'<span class="jc-badge" style="color:{r_fg};background:{r_bg};'
            f'border-color:{r_fg}44;">{r_label}</span>'
        )
    else:
        remote_badge = ""

    # ── Source ────────────────────────────────────────────────────────────────
    source      = _s(job.get("source")).upper()
    source_html = f'<span class="jc-source">{escape(source)}</span>' if source else ""

    # ── Skills ────────────────────────────────────────────────────────────────
    skills = job.get("skills") or []
    if not isinstance(skills, list):
        skills = []
    pills  = "".join(f'<span class="jc-pill">{escape(str(s))}</span>' for s in skills[:6] if s)
    n_more = len(skills) - 6
    more   = f'<span class="jc-more">+{n_more}</span>' if n_more > 0 else ""
    if not skills:
        pills = '<span class="jc-more" style="font-style:italic;color:#D5CFC5;">No skills extracted</span>'

    # ── Description ──────────────────────────────────────────────────────────
    desc = escape(_s(job.get("description"), "No description available."))

    # ── Assemble ─────────────────────────────────────────────────────────────
    sen_part = f'<span class="jc-dot"></span>{sen_badge}' if sen_badge else ""
    ai_part  = f'<span class="jc-dot"></span>{ai_badge}'  if is_ai    else ""

    return (
        f'<div class="jc jc-tier-{tier}">'

        # Quality tag (absolute positioned top-right)
        f'{quality_tag}'

        # ── Header ──
        f'<div class="jc-top">'
        f'<div class="jc-circle" style="background:{bg};color:{fg};border-color:{fg}33;">{initial}</div>'
        f'<div class="jc-head">'
        f'<div class="jc-title-row">'
        f'<span class="jc-title">{title}</span>'
        f'{sen_badge}'
        f'</div>'
        f'<div class="jc-meta">'
        f'<span class="jc-company">{company}</span>'
        f'{loc_html}{time_html}{sen_part if not sen_badge else ""}{ai_part}'
        f'</div>'
        f'</div>'
        f'</div>'

        # ── Salary + work type ──
        f'<div class="jc-mid">'
        f'{salary_html}'
        f'<div class="jc-mid-r">{remote_badge}{source_html}</div>'
        f'</div>'

        # ── Skills ──
        f'<div class="jc-skills">{pills}{more}</div>'

        # ── Description + apply ──
        f'<div class="jc-bot">'
        f'<p class="jc-desc">{desc}</p>'
        f'<div class="jc-footer-r">'
        f'<a class="jc-apply" href="{url}" target="_blank" rel="noopener">Apply &#8594;</a>'
        f'</div>'
        f'</div>'

        # Score bar (visible only for strong tier via CSS)
        f'<span class="jc-score-bar"></span>'

        f'</div>'
    )


# ── Component 6 — Empty state ─────────────────────────────────────────────────

_SUGGESTED_SEARCHES = [
    "Python Engineer", "Data Scientist", "DevOps", "Remote AWS",
    "Senior Backend", "ML Engineer", "React Frontend", "Kubernetes",
]


def _render_empty_state(term: str = "", total_jobs: int = 0) -> None:
    term_display = f'&quot;{escape(term)}&quot;' if term else "your filters"

    chips = "".join(
        f'<span style="'
        f'display:inline-flex;'
        f'font-family:DM Mono,monospace;'
        f'font-size:11px;font-weight:500;'
        f'color:#78716C;'
        f'background:#FFFFFF;'
        f'border:1px solid #D5CFC5;'
        f'border-radius:4px;'
        f'padding:5px 12px;'
        f'margin:4px;'
        f'cursor:pointer;'
        f'transition:all 0.15s;"'
        f'onmouseover="'
        f"this.style.borderColor='#C8102E';"
        f"this.style.color='#1C1917';\""
        f'onmouseout="'
        f"this.style.borderColor='#D5CFC5';"
        f"this.style.color='#78716C';\""
        f'>{s}</span>'
        for s in _SUGGESTED_SEARCHES
    )

    st.markdown(f"""
<div style="
    text-align:center;
    padding:72px 24px 80px;
    background:#FFFFFF;
    border:1px solid #E7E3DC;
    border-radius:12px;
    margin:16px 0;">

  <div style="
      font-family:'DM Mono',monospace;
      font-size:56px;
      color:#E7E3DC;
      margin-bottom:20px;
      line-height:1;">
    &#8709;
  </div>

  <h3 style="
      font-family:'Playfair Display',Georgia,serif;
      font-size:20px;
      font-weight:700;
      color:#1C1917;
      margin:0 0 10px;
      letter-spacing:-0.3px;">
    No jobs found for {term_display}
  </h3>

  <p style="
      font-family:Outfit,sans-serif;
      font-size:14px;
      color:#78716C;
      margin:0 auto 28px;
      max-width:380px;
      line-height:1.6;">
    Try a broader search term,
    remove a filter, or pick one
    of these popular searches:
  </p>

  <div style="
      display:flex;
      flex-wrap:wrap;
      justify-content:center;
      max-width:500px;
      margin:0 auto 32px;">
    {chips}
  </div>

  <div style="
      font-family:'DM Mono',monospace;
      font-size:10px;
      letter-spacing:0.14em;
      text-transform:uppercase;
      color:#A8A29E;">
    {total_jobs:,} jobs in database — try a different search
  </div>

</div>
    """, unsafe_allow_html=True)


# ── Detail panel (full description on expand) ─────────────────────────────────

def _render_detail(job) -> None:
    desc = strip_html(_s(job.get("description")), max_length=5000)
    st.markdown(
        f'<div style="border-top:1px solid #E7E3DC;margin:4px 0 12px;"></div>',
        unsafe_allow_html=True,
    )
    full = desc or "No description available."
    st.markdown(
        f'<p style="font-size:10px;font-weight:700;color:#A8A29E;'
        f'text-transform:uppercase;letter-spacing:0.07em;margin:0 0 8px;">Full Description</p>'
        f'<p style="font-size:13px;color:#78716C;line-height:1.75;'
        f'white-space:pre-wrap;margin:0;">{escape(full)}</p>',
        unsafe_allow_html=True,
    )


# ── Main render ───────────────────────────────────────────────────────────────

def render() -> None:
    try:
        _render_browse_jobs()
    except Exception as e:
        st.markdown(f"""
        <div style="text-align:center;padding:64px 24px;">
          <div style="font-size:48px;margin-bottom:16px;">⚠️</div>
          <h3 style="color:#1C1917;font-size:18px;font-weight:700;margin-bottom:8px;">
            Couldn't load jobs
          </h3>
          <p style="color:#78716C;font-size:14px;margin-bottom:16px;">
            Try refreshing the page.
          </p>
          <code style="font-size:11px;color:#A8A29E;background:#F0ECE4;
                       padding:4px 10px;border-radius:4px;">
            {str(e)[:100]}
          </code>
        </div>
        """, unsafe_allow_html=True)


@st.cache_data(ttl=300)
def _cached_top_skills_bj():
    """Lightweight skill index for market context strip (rank + salary)."""
    try:
        from jobeai.analytics.queries import get_top_skills, get_skill_salary_matrix
        skills_df  = get_top_skills(25)
        matrix     = get_skill_salary_matrix(25)
        sal_map    = {str(r.get("skill", "")).lower(): int(r.get("avg_salary") or 0) // 1000
                      for r in matrix if r.get("avg_salary")}
        result = {}
        for i, row in skills_df.iterrows():
            nm  = str(row.get("skill", ""))
            pct = int(float(row.get("pct", 0)))
            sal = sal_map.get(nm.lower(), 0)
            result[nm.lower()] = {"rank": int(i) + 1, "pct": pct, "sal_k": sal, "name": nm}
        return result
    except Exception:
        return {}


def _render_market_context_strip(search: str, total_count: int) -> None:
    """Mini insight bar shown when user searches for a skill/term."""
    if not search or not search.strip():
        return
    term = search.strip().lower()
    skills_idx = _cached_top_skills_bj()

    # Find best matching skill in index
    meta = None
    for key, val in skills_idx.items():
        if term in key or key in term:
            meta = val
            break

    if meta is None:
        return  # Only show strip when we have real skill context

    rank   = meta["rank"]
    pct    = meta["pct"]
    sal_k  = meta["sal_k"]
    nm     = meta["name"]

    rank_icon  = "🥇" if rank == 1 else ("🥈" if rank == 2 else ("🥉" if rank == 3 else "⚡"))
    rank_label = f"#{rank} most demanded" if rank <= 10 else f"Top {rank} skill"
    sal_label  = f"${sal_k}k median salary" if sal_k else ""
    pct_label  = f"{pct}% of postings" if pct else ""

    chips = [
        (rank_icon, rank_label, "#B45309", "rgba(245,158,11,.1)"),
    ]
    if sal_k:
        chips.append(("💰", sal_label, "#1D6B48", "rgba(29,107,72,.1)"))
    if pct:
        chips.append(("📈", pct_label, "#6D28D9", "rgba(109,40,217,.1)"))
    chips.append(("💼", f"{total_count:,} jobs found", "#1E40AF", "rgba(30,64,175,.1)"))

    chips_html = "".join(
        f'<div style="display:inline-flex;align-items:center;gap:5px;'
        f'background:{bg};border:1px solid {color}33;border-radius:20px;'
        f'padding:5px 12px;font-size:12px;color:{color};font-weight:600;'
        f'font-family:\'Outfit\',sans-serif;white-space:nowrap;">'
        f'<span>{icon}</span><span>{label}</span></div>'
        for icon, label, color, bg in chips
    )
    st.markdown(
        f'<div style="display:flex;flex-wrap:wrap;gap:8px;padding:12px 0 16px;">'
        f'{chips_html}</div>',
        unsafe_allow_html=True,
    )


def _render_browse_jobs() -> None:
    _init_state()

    # ── Total jobs for header subtitle ────────────────────────────────────────
    try:
        from jobeai.analytics.queries import overview_metrics
        _total_jobs = overview_metrics().get("total_jobs", 0)
    except Exception:
        _total_jobs = 0

    # ── Section 1: Page header ────────────────────────────────────────────────
    page_header(
        "Find My Jobs",
        f"Search {_total_jobs:,} real tech jobs — filter by skill, salary, location",
        "🔍",
    )

    # ── Section 2: Premium search bar ────────────────────────────────────────
    st.markdown('<div class="jb-search-wrap">', unsafe_allow_html=True)
    st.text_input(
        label="search",
        placeholder=f"Search {_total_jobs:,} jobs — title, company, skill, keyword…",
        label_visibility="collapsed",
        key="browse_q",
    )
    st.markdown('</div>', unsafe_allow_html=True)

    # ── Search stats strip (animates in when query active) ────────────────────
    search = _s(st.session_state.get("browse_q"))
    if search and len(search.strip()) >= 2:
        try:
            hints = search_stats(search)
            count = hints.get("count", 0) if hints else 0
            if count > 0:
                med = hints.get("median_salary") or 0
                co  = hints.get("top_company", "")

                sal_chip = (
                    f'<span style="display:inline-flex;align-items:center;gap:5px;'
                    f'background:rgba(29,107,72,0.07);border:1px solid rgba(29,107,72,0.18);'
                    f'border-radius:4px;padding:3px 10px;">'
                    f'<span style="font-size:11px;">&#x1F4B0;</span>'
                    f'<span style="font-family:\'DM Mono\',monospace;font-size:12px;'
                    f'font-weight:500;color:#1D6B48;">${int(med)//1000}k median</span>'
                    f'</span>'
                ) if med and med > 0 else ""

                co_chip = (
                    f'<span style="display:inline-flex;align-items:center;gap:5px;'
                    f'background:rgba(30,64,175,0.06);border:1px solid rgba(30,64,175,0.16);'
                    f'border-radius:4px;padding:3px 10px;">'
                    f'<span style="font-size:11px;">&#x1F3E2;</span>'
                    f'<span style="font-family:\'Outfit\',sans-serif;font-size:12px;'
                    f'font-weight:500;color:#1E40AF;">{escape(str(co))}</span>'
                    f'</span>'
                ) if co else ""

                st.markdown(
                    f'<div style="display:flex;align-items:center;gap:10px;'
                    f'padding:8px 0 4px;flex-wrap:wrap;'
                    f'animation:fadeUp 0.2s ease-out both;">'
                    f'<div style="display:flex;align-items:baseline;gap:5px;">'
                    f'<span style="font-family:\'DM Mono\',monospace;font-size:18px;'
                    f'font-weight:500;color:#1C1917;letter-spacing:-0.03em;">{count:,}</span>'
                    f'<span style="font-family:\'Outfit\',sans-serif;font-size:13px;'
                    f'color:#78716C;">jobs matching</span>'
                    f'<span style="font-family:\'DM Mono\',monospace;font-size:13px;'
                    f'font-weight:500;color:#C8102E;">'
                    f'&ldquo;{escape(search)}&rdquo;</span>'
                    f'</div>'
                    f'<div style="display:flex;align-items:center;gap:6px;">'
                    f'{sal_chip}{co_chip}'
                    f'</div>'
                    f'</div>',
                    unsafe_allow_html=True,
                )
        except Exception:
            pass

    # ── Section 3: Filter row (5 columns) ─────────────────────────────────────
    fc1, fc2, fc3, fc4, fc5, fc6 = st.columns([1.4, 1, 1, 1, 1, 1])

    with fc1:
        st.selectbox(
            "Role",
            ["All Roles", "Software Engineering", "Data / Analytics",
             "DevOps / Platform", "AI / ML", "Product", "Design / UX", "Security"],
            key="browse_role",
            label_visibility="collapsed",
        )

    with fc2:
        try:
            _codes = available_countries()
        except Exception:
            _codes = ["US", "GB", "DE"]
        _country_opts = ["All Countries"] + [
            f"{get_flag(c)} {c}" for c in _codes
        ]
        st.selectbox(
            "Country", _country_opts,
            key="browse_country",
            label_visibility="collapsed",
        )

    with fc3:
        st.selectbox(
            "Work type",
            ["Any Type", "Remote", "Hybrid", "On-site"],
            key="browse_remote",
            label_visibility="collapsed",
        )

    with fc4:
        st.selectbox(
            "Level",
            ["Any Level", "Junior", "Mid", "Senior", "Lead", "Staff", "Principal"],
            key="browse_seniority",
            label_visibility="collapsed",
        )

    with fc5:
        st.selectbox(
            "Salary",
            ["Any Salary", "$50k+", "$80k+", "$100k+", "$120k+", "$150k+"],
            key="browse_salary",
            label_visibility="collapsed",
        )

    with fc6:
        st.selectbox(
            "Sort",
            ["Newest first", "Salary: High→Low", "Salary: Low→High"],
            key="browse_sort",
            label_visibility="collapsed",
        )

    st.button("✕  Clear filters", on_click=_clear_filters)

    # ── Active filter pills ──────────────────────────────────────────
    _active = {
        "browse_role":      ("All Roles",      "browse_role"),
        "browse_country":   ("All Countries",  "browse_country"),
        "browse_remote":    ("Any Type",       "browse_remote"),
        "browse_seniority": ("Any Level",      "browse_seniority"),
        "browse_salary":    ("Any Salary",     "browse_salary"),
    }
    _pills = [(k, st.session_state.get(k, d)) for k, (d, _) in _active.items()
              if st.session_state.get(k, d) != d]
    if _pills:
        pill_cols = st.columns(len(_pills) + 4)
        for idx2, (key, val) in enumerate(_pills):
            with pill_cols[idx2]:
                label = val.split()[-1] if '✉️' not in val else val
                if st.button(f"{val} ×", key=f"rmpill_{key}"):
                    st.session_state[key] = _active[key][0]
                    st.rerun()

    # ── Read current filter values ────────────────────────────────────────────
    role_f     = _s(st.session_state.get("browse_role"),      "All Roles")
    _raw_cty   = _s(st.session_state.get("browse_country"),   "All Countries")
    country_f  = _raw_cty.split()[-1] if _raw_cty not in ("All Countries", "") else "All Countries"
    remote_f   = _s(st.session_state.get("browse_remote"),    "Any Type")
    seniority_f= _s(st.session_state.get("browse_seniority"), "Any Level")
    salary_f   = _s(st.session_state.get("browse_salary"),    "Any Salary")
    sort_f     = _s(st.session_state.get("browse_sort"),      "Newest first")

    # Reset to page 1 on filter change
    filter_sig = (search, role_f, country_f, remote_f, seniority_f, salary_f, sort_f)
    prev_sig   = st.session_state.get("_filter_sig")
    if prev_sig is not None and prev_sig != filter_sig:
        st.session_state["browse_page"] = 1
    st.session_state["_filter_sig"] = filter_sig

    current_page = max(1, int(st.session_state.get("browse_page", 1)))

    # ── Server-side query ─────────────────────────────────────────────────────
    with st.spinner("🔍 Searching…"):
        try:
            result = load_jobs_page(
                search=search,
                role=role_f,
                country=country_f,
                remote=remote_f,
                seniority=seniority_f,
                salary=salary_f,
                sort_by=sort_f,
                page=current_page,
                page_size=PAGE_SIZE,
            )
        except Exception as exc:
            st.error("Unable to load jobs. Is PostgreSQL running?", icon="❌")
            with st.expander("Technical details"):
                st.code(str(exc))
            return

    jobs        = result["jobs"]
    total_count = result["total"]
    total_pages = result["pages"]
    current_page = min(current_page, total_pages)

    has_filters = any([
        search,
        role_f      not in ("All Roles",),
        country_f   not in ("All Countries",),
        remote_f    not in ("Any Type",),
        seniority_f not in ("Any Level",),
        salary_f    not in ("Any Salary",),
    ])

    # ── Market context strip (when search term entered) ───────────────────────
    _render_market_context_strip(search, total_count)

    # ── Section 4: Results count bar ─────────────────────────────────────────
    results_label = "jobs match your filters" if has_filters else "jobs in database"
    st.markdown(
        f'<div style="display:flex;align-items:center;justify-content:space-between;'
        f'padding:14px 0 10px;border-bottom:1px solid #E7E3DC;margin-bottom:16px;">'
        f'<div style="display:flex;align-items:baseline;gap:8px;">'
        f'<span style="font-family:\'DM Mono\',monospace;font-size:22px;'
        f'font-weight:700;color:#1C1917;letter-spacing:-0.04em;">{total_count:,}</span>'
        f'<span style="font-family:\'Outfit\',sans-serif;font-size:14px;'
        f'color:#78716C;">{results_label}</span>'
        f'</div>'
        f'<span style="font-family:\'DM Mono\',monospace;font-size:11px;'
        f'color:#A8A29E;letter-spacing:0.02em;">'
        f'{current_page} / {total_pages}</span>'
        f'</div>',
        unsafe_allow_html=True,
    )

    # ── Section 6: Empty state ────────────────────────────────────────────────
    if total_count == 0 or not jobs:
        _render_empty_state(search, _total_jobs)
        return

    # ── Section 5: Job cards ──────────────────────────────────────────────────
    for i, job in enumerate(jobs):
        try:
            job_id  = str(job.get("id", i))
            job_url = _s(job.get("source_url"))

            st.markdown(render_job_card(job), unsafe_allow_html=True)

            # Save / unsave
            btn_c1, _ = st.columns([1, 6])
            with btn_c1:
                saved = st.session_state.get("saved_jobs", {})
                is_saved = job_id in saved
                if is_saved:
                    if st.button("\U0001f516 Saved", key=f"unsave_{job_id}_{i}", use_container_width=True):
                        del st.session_state["saved_jobs"][job_id]
                        st.rerun()
                else:
                    if st.button("+ Save", key=f"save_{job_id}_{i}", use_container_width=True):
                        st.session_state.setdefault("saved_jobs", {})[job_id] = {
                            "job": job,
                            "status": "saved",
                            "notes": "",
                            "saved_at": datetime.now(timezone.utc),
                        }
                        st.rerun()

        except Exception:
            st.warning("Could not render this card.", icon="⚠️")

    # ── Section 7: Pagination ──────────────────────────────────────────────────
    if total_pages > 1:
        st.markdown("<br>", unsafe_allow_html=True)
        pcols = st.columns([1, 3, 1])
        with pcols[0]:
            if current_page > 1:
                if st.button("← Prev", use_container_width=True):
                    st.session_state["browse_page"] = current_page - 1
                    st.rerun()
        with pcols[1]:
            st.markdown(
                f'<div style="text-align:center;font-family:\'DM Mono\',monospace;'
                f'font-size:12px;color:#A8A29E;padding:10px 0;">'
                f'Page {current_page} of {total_pages} &middot; {total_count:,} results</div>',
                unsafe_allow_html=True,
            )
        with pcols[2]:
            if current_page < total_pages:
                if st.button("Next →", use_container_width=True):
                    st.session_state["browse_page"] = current_page + 1
                    st.rerun()


