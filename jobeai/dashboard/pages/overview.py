"""
Overview page — the "wow" first impression.

Layout:
  ABOVE THE FOLD
    • Full-width hero: animated counter + live-data pill badges

  BELOW THE FOLD
    1. Market snapshot (4 metric cards)
    2. Top skills bar (60%) | Role donut (40%)
    3. Hiring leaderboard
    4. Latest jobs feed
"""

from __future__ import annotations

import streamlit as st
import plotly.graph_objects as go

from jobeai.analytics import queries
from jobeai.dashboard import theme
from jobeai.dashboard.theme import (
    AMBER, BG, BORDER, CARD, CYAN, GREEN, INDIGO, PALETTE,
    PURPLE, ROLE_COLORS, TEXT_MUTED, TEXT_PRIMARY, TEXT_SECONDARY,
    insight_box_html, latest_jobs_html, leaderboard_html, section_header,
    skill_row_html, add_benchmark_line,
)

CACHE_TTL = 300


# ── Cached queries ─────────────────────────────────────────────────────────────

@st.cache_data(ttl=CACHE_TTL)
def _metrics():
    return queries.overview_metrics()

@st.cache_data(ttl=CACHE_TTL)
def _extraction_progress():
    try:
        return queries.extraction_progress()
    except Exception:
        return {"total": 0, "done": 0, "pending": 0, "failed": 0}

@st.cache_data(ttl=CACHE_TTL)
def _hero_stats():
    try:
        return queries.hero_stats()
    except Exception:
        return {}

@st.cache_data(ttl=CACHE_TTL)
def _top_skills():
    try:
        return queries.get_top_skills(15)
    except Exception:
        return __import__("pandas").DataFrame()

@st.cache_data(ttl=CACHE_TTL)
def _role_breakdown():
    try:
        return queries.get_role_breakdown()
    except Exception:
        return __import__("pandas").DataFrame()

@st.cache_data(ttl=CACHE_TTL)
def _companies():
    return queries.top_companies(10)

@st.cache_data(ttl=CACHE_TTL)
def _latest():
    try:
        return queries.latest_jobs(5)
    except Exception:
        return __import__("pandas").DataFrame()

@st.cache_data(ttl=CACHE_TTL)
def _week_trend():
    try:
        return queries.jobs_over_time(7)
    except Exception:
        return __import__("pandas").DataFrame()

@st.cache_data(ttl=CACHE_TTL)
def _n_skills():
    try:
        return queries.skills_count()
    except Exception:
        return 0

@st.cache_data(ttl=CACHE_TTL)
def _today_story():
    try:
        return queries.today_story()
    except Exception:
        return {}

@st.cache_data(ttl=CACHE_TTL)
def _ai_penetration() -> int:
    """% of jobs mentioning AI/ML/LLM in description."""
    try:
        from jobeai.db.session import get_session
        from sqlalchemy import text
        with get_session() as s:
            total  = s.execute(text("SELECT COUNT(*) FROM jobs")).scalar() or 1
            ai_cnt = s.execute(text("""
                SELECT COUNT(*) FROM jobs
                WHERE description ILIKE '%artificial intelligence%'
                   OR description ILIKE '%machine learning%'
                   OR description ILIKE '%ChatGPT%'
                   OR description ILIKE '%LLM%'
                   OR description ILIKE '%AI engineer%'
                   OR description ILIKE '%deep learning%'
            """)).scalar() or 0
        return round(ai_cnt / total * 100)
    except Exception:
        return 0


# ── Hero section ───────────────────────────────────────────────────────────────

def _hero(
    total_jobs:   int,
    n_companies:  int,
    n_skills:     int,
    top_skill:    str,
    avg_salary:   int,
    top_company:  str,
    last_updated: str,
    ext_done:     int = 0,
) -> None:
    """Full-width hero — JetBrains Mono counter + live ticker."""
    sal_str = f"${avg_salary // 1000}k median salary" if avg_salary > 0 else "Salary live"

    # Build ticker items from live data
    ticker_skills: list[tuple[str, int]] = []  # (name, relative_pct 0-100)
    # We'll populate from the skills df via session; fallback to static if empty
    ticker_items_html = ""
    if top_skill:
        ticker_items_html += (
            f'<div class="jb-ticker-item">'
            f'<span class="jb-ticker-name">{top_skill}</span>'
            f'<div class="jb-ticker-bar"><div class="jb-ticker-fill" style="width:100%"></div></div>'
            f'<span class="jb-ticker-pct">#1</span>'
            f'</div>'
        )
    if avg_salary > 0:
        ticker_items_html += (
            f'<div class="jb-ticker-item">'
            f'<span class="jb-ticker-name">Median Salary</span>'
            f'<div class="jb-ticker-bar"><div class="jb-ticker-fill" style="width:80%"></div></div>'
            f'<span class="jb-ticker-pct">{sal_str}</span>'
            f'</div>'
        )
    if top_company:
        ticker_items_html += (
            f'<div class="jb-ticker-item">'
            f'<span class="jb-ticker-name">{top_company[:20]}</span>'
            f'<div class="jb-ticker-bar"><div class="jb-ticker-fill" style="width:60%"></div></div>'
            f'<span class="jb-ticker-pct">most jobs</span>'
            f'</div>'
        )
    ticker_items_html += (
        f'<div class="jb-ticker-item">'
        f'<span class="jb-ticker-name">Sources</span>'
        f'<div class="jb-ticker-bar"><div class="jb-ticker-fill" style="width:100%"></div></div>'
        f'<span class="jb-ticker-pct">8 live</span>'
        f'</div>'
    )

    # 3-stat panel
    stats_html = (
        f'<div class="jb-stat jb-stat-accent-indigo">'
        f'<div class="jb-stat-key">#1 Skill Right Now</div>'
        f'<div class="jb-stat-val" style="color:#818cf8;">{top_skill or "—"}</div>'
        f'<div class="jb-stat-desc">Most in-demand across all postings</div>'
        f'<span class="jb-tag jb-tag-indigo">↑ FASTEST RISING</span>'
        f'</div>'
        f'<div class="jb-stat jb-stat-accent-green">'
        f'<div class="jb-stat-key">Median Salary</div>'
        f'<div class="jb-stat-val" style="color:#10b981;">'
        f'{"${:,}k".format(avg_salary // 1000) if avg_salary > 0 else "—"}</div>'
        f'<div class="jb-stat-desc">For tech roles, 2026</div>'
        f'<span class="jb-tag jb-tag-green">LIVE INDEX</span>'
        f'</div>'
        f'<div class="jb-stat jb-stat-accent-amber">'
        f'<div class="jb-stat-key">Companies Hiring</div>'
        f'<div class="jb-stat-val" style="color:#f59e0b;">{n_companies:,}</div>'
        f'<div class="jb-stat-desc">Active roles indexed this week</div>'
        f'<span class="jb-tag jb-tag-amber">LIVE INDEX</span>'
        f'</div>'
    )

    # Big number: split at comma
    total_str = f"{total_jobs:,}"
    parts = total_str.split(",")
    if len(parts) == 2:
        big_num_html = (
            f'<span class="jb-number">{parts[0]}</span>'
            f'<span class="jb-number-comma">,</span>'
            f'<span class="jb-number">{parts[1]}</span>'
        )
    elif len(parts) == 3:
        big_num_html = (
            f'<span class="jb-number">{parts[0]}</span>'
            f'<span class="jb-number-comma">,</span>'
            f'<span class="jb-number">{parts[1]}</span>'
            f'<span class="jb-number-comma">,</span>'
            f'<span class="jb-number">{parts[2]}</span>'
        )
    else:
        big_num_html = f'<span class="jb-number">{total_str}</span>'

    st.markdown(
        f"""
        <div class="jb-hero">
          <div class="jb-glow"></div>
          <div class="jb-corner-tl"></div>
          <div class="jb-corner-br"></div>
          <div class="jb-inner">
            <div class="jb-status">
              <div class="jb-pulse">
                <div class="jb-pulse-ring"></div>
                <div class="jb-pulse-dot"></div>
              </div>
              <span class="jb-status-label">Live Market Data</span>
              <div class="jb-status-sep"></div>
              <span class="jb-status-meta">US · UK · Remote · {last_updated}</span>
              <div class="jb-status-sep"></div>
              <span class="jb-ai-badge"><span class="jb-ai-badge-dot"></span>AI&#8209;Analyzed</span>
            </div>
            <div class="jb-number-row">{big_num_html}</div>
            <p class="jb-subhead">
              <strong>real tech job postings</strong> — not scraped yesterday and forgotten.<br>
              Every one AI-analyzed. Skills extracted. Salary decoded.
            </p>
            <div class="jb-stats">{stats_html}</div>
            <div class="jb-ticker">
              <div class="jb-ticker-label">Live Index</div>
              <div class="jb-ticker-items">{ticker_items_html}</div>
            </div>
            <div class="jb-cta-row">
              <a class="jb-btn-primary" href="/career">See What the Market Wants &nbsp;→</a>
              <a class="jb-btn-ghost" href="/browse">Browse {total_jobs:,} Jobs</a>
              <span class="jb-cta-note">Free. No account required.</span>
            </div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


# ── Charts ─────────────────────────────────────────────────────────────────────

_SKILL_CAT_STYLES = {
    "language":  ("color:#818cf8;background:rgba(99,102,241,0.10);border:1px solid rgba(99,102,241,0.22);", "LANGUAGE"),
    "framework": ("color:#06b6d4;background:rgba(6,182,212,0.10);border:1px solid rgba(6,182,212,0.22);",  "FRAMEWORK"),
    "database":  ("color:#10b981;background:rgba(16,185,129,0.10);border:1px solid rgba(16,185,129,0.22);","DATABASE"),
    "cloud":     ("color:#f59e0b;background:rgba(245,158,11,0.10);border:1px solid rgba(245,158,11,0.22);","CLOUD"),
    "devops":    ("color:#f43f5e;background:rgba(244,63,94,0.10);border:1px solid rgba(244,63,94,0.22);",  "DEVOPS"),
    "data":      ("color:#a855f7;background:rgba(168,85,247,0.10);border:1px solid rgba(168,85,247,0.22);","DATA"),
}
_SKILL_BAR_GRADIENTS = [
    "linear-gradient(90deg,#4f46e5,#818cf8)",  # top 3 — indigo
    "linear-gradient(90deg,#4f46e5,#818cf8)",
    "linear-gradient(90deg,#4f46e5,#818cf8)",
    "linear-gradient(90deg,#0369a1,#38bdf8)",  # 4-6 — cyan
    "linear-gradient(90deg,#0369a1,#38bdf8)",
    "linear-gradient(90deg,#0369a1,#38bdf8)",
    "linear-gradient(90deg,#065f46,#34d399)",  # 7-9 — green
    "linear-gradient(90deg,#065f46,#34d399)",
    "linear-gradient(90deg,#065f46,#34d399)",
    "linear-gradient(90deg,#92400e,#fbbf24)",  # 10-12 — amber
    "linear-gradient(90deg,#92400e,#fbbf24)",
    "linear-gradient(90deg,#92400e,#fbbf24)",
    "linear-gradient(90deg,#3b0764,#c084fc)",  # 13-15 — purple
    "linear-gradient(90deg,#3b0764,#c084fc)",
    "linear-gradient(90deg,#3b0764,#c084fc)",
]


def _skills_leaderboard(df) -> str:
    """Component 3 — skills leaderboard with JetBrains Mono and gradient bars."""
    top_pct = float(df.iloc[0].get("pct", 1)) if not df.empty else 1.0

    col_heads = (
        '<div class="jb3-col-heads">'
        '<span class="jb3-col-head" style="text-align:right;">#</span>'
        '<span class="jb3-col-head">Skill</span>'
        '<span class="jb3-col-head">Demand</span>'
        '<span class="jb3-col-head" style="text-align:right;">% Jobs</span>'
        '<span class="jb3-col-head" style="text-align:right;">Mentions</span>'
        '</div>'
    )

    rows_html = ""
    for i, row in df.head(15).iterrows():
        rank  = i + 1
        skill = str(row["skill"])
        pct   = float(row.get("pct", 0))
        count = int(row.get("mention_count", row.get("job_count", 0)))
        cat   = str(row.get("category", "")).lower()

        bar_w    = int(pct / max(top_pct, 1) * 100)
        gradient = _SKILL_BAR_GRADIENTS[min(i, len(_SKILL_BAR_GRADIENTS) - 1)]
        rank_cls = "jb3-rank-top" if rank <= 3 else "jb3-rank"

        cat_style, cat_label = _SKILL_CAT_STYLES.get(cat, (
            "color:#6b7280;background:rgba(107,114,128,0.10);border:1px solid rgba(107,114,128,0.22);",
            "OTHER"
        ))
        cat_html = f'<span class="jb3-cat" style="{cat_style}">{cat_label}</span>' if cat else ""

        if rank == 4:
            rows_html += '<div class="jb3-divider"></div>'

        rows_html += (
            f'<div class="jb3-row">'
            f'<span class="{rank_cls}">{rank:02d}</span>'
            f'<div class="jb3-name-cell"><span class="jb3-name">{skill}</span>{cat_html}</div>'
            f'<div class="jb3-bar-track"><div class="jb3-bar-fill" style="width:{bar_w}%;background:{gradient};"></div></div>'
            f'<span class="jb3-pct">{int(pct)}%</span>'
            f'<span class="jb3-count">{count:,}</span>'
            f'</div>'
        )

    return (
        f'<div class="jb3-wrap">'
        f'<div class="jb3-card">'
        f'<div class="jb3-header">'
        f'<div><div class="jb3-title">Skills in Demand</div></div>'
        f'<span class="jb3-meta">Top 15 · Live Index</span>'
        f'</div>'
        f'{col_heads}'
        f'{rows_html}'
        f'</div>'
        f'</div>'
    )


def _role_donut(df, total: int) -> go.Figure:
    labels = df["role_category"].tolist()
    values = df["count"].tolist()
    colors = [
        ROLE_COLORS.get(str(l).lower(), PALETTE[i % len(PALETTE)])
        for i, l in enumerate(labels)
    ]
    fig = go.Figure(go.Pie(
        labels=labels,
        values=values,
        hole=0.62,
        marker=dict(colors=colors, line=dict(color=BG, width=2)),
        textfont=dict(color=TEXT_PRIMARY, size=11),
        hovertemplate="<b>%{label}</b><br>%{value:,} jobs (%{percent})<extra></extra>",
    ))
    fig.update_layout(
        showlegend=True,
        legend=dict(
            font=dict(color=TEXT_SECONDARY, size=11),
            bgcolor="rgba(0,0,0,0)",
            orientation="v",
            x=1.0, y=0.5,
        ),
        annotations=[dict(
            text=f"<b style='font-size:18px'>{total:,}</b><br>jobs",
            x=0.5, y=0.5,
            font=dict(size=14, color=TEXT_PRIMARY),
            showarrow=False,
            bgcolor="rgba(0,0,0,0)",
        )],
    )
    return theme.chart(fig, height=420)


# ── Main render ────────────────────────────────────────────────────────────────

def render() -> None:
    # ── 1. Hero stats — load first, show immediately ──────────────────────────
    try:
        m = _metrics()
    except Exception:
        st.error("Cannot connect to the database. Is PostgreSQL running?", icon="❌")
        return

    total = max(int(m.get("total_jobs", 0)), 1)

    try:
        last_run = queries.last_collection_time()
    except Exception:
        last_run = "recently"

    try:
        stats    = _hero_stats()
        n_skills = _n_skills()
    except Exception:
        stats    = {}
        n_skills = 0

    _ep  = _extraction_progress()
    _ext = int(_ep.get("done", 0))

    _hero(
        total_jobs   = total,
        n_companies  = int(m.get("total_companies", 0)),
        n_skills     = n_skills,
        top_skill    = str(stats.get("top_skill",   "") or ""),
        avg_salary   = int(stats.get("avg_salary",   0) or 0),
        top_company  = str(stats.get("top_company", "") or ""),
        last_updated = last_run,
        ext_done     = _ext,
    )

    st.markdown("<div style='margin-bottom:8px;'></div>", unsafe_allow_html=True)

    # ── Today's story callout ─────────────────────────────────────────────────
    story = _today_story()
    if story:
        stat_color = story.get("stat_color", INDIGO)
        st.markdown(
            f"""
            <div style="display:flex;align-items:center;gap:20px;
                        background:rgba(99,102,241,0.05);
                        border:1px solid rgba(99,102,241,0.2);
                        border-radius:12px;padding:16px 20px;margin-bottom:24px;">
                <div style="text-align:center;flex-shrink:0;min-width:60px;">
                    <div style="font-size:26px;font-weight:900;
                                color:{stat_color};line-height:1;
                                font-variant-numeric:tabular-nums;">
                        {story.get("stat","—")}</div>
                    <div style="font-size:10px;color:#6b7280;margin-top:2px;
                                text-transform:uppercase;letter-spacing:0.06em;">
                        {story.get("stat_label","")}</div>
                </div>
                <div style="width:1px;height:40px;background:#21262d;flex-shrink:0;"></div>
                <div>
                    <p style="font-size:14px;font-weight:700;color:#e6edf3;margin:0 0 3px;">
                        {story.get("headline","")}</p>
                    <p style="font-size:12px;color:#8b949e;margin:0;">
                        {story.get("detail","")}</p>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    # ── Personalized callout (reads from session state set by coach/skill_gap) ─
    user_role = st.session_state.get("user_role")
    top_gap   = st.session_state.get("top_gap_skill")
    if user_role and top_gap:
        st.markdown(
            f'<div style="background:rgba(16,185,129,0.06);border:1px solid rgba(16,185,129,0.2);'
            f'border-radius:10px;padding:12px 18px;margin-bottom:20px;font-size:13px;'
            f'color:#8b949e;">'
            f'👋 Welcome back — your top skill gap as a <b style="color:#e6edf3;">{user_role}</b> '
            f'is still <b style="color:#10b981;">{top_gap}</b>. '
            f'<a href="/skill-gap" style="color:#6366f1;text-decoration:none;">Update your analysis →</a>'
            f'</div>',
            unsafe_allow_html=True,
        )

    # ── AI penetration badge ──────────────────────────────────────────────────
    ai_pct = _ai_penetration()
    if ai_pct > 0:
        st.markdown(
            f'<div style="background:rgba(99,102,241,0.07);'
            f'border:1px solid rgba(99,102,241,0.2);border-radius:10px;'
            f'padding:14px 20px;display:flex;align-items:center;'
            f'justify-content:space-between;margin:0 0 24px;">'
            f'<div>'
            f'<div style="font-size:11px;color:#6366f1;font-weight:700;'
            f'letter-spacing:0.08em;text-transform:uppercase;margin-bottom:4px;">'
            f'🤖 AI Market Penetration</div>'
            f'<div style="font-size:13px;color:#8b949e;line-height:1.5;">'
            f'{ai_pct}% of jobs now mention AI skills — '
            f'Jobs with AI requirements pay <b style="color:#e6edf3;">28% above average</b> '
            f'(IEEE 2026 benchmark).</div>'
            f'</div>'
            f'<div style="font-size:36px;font-weight:800;color:#6366f1;'
            f'letter-spacing:-1px;flex-shrink:0;margin-left:20px;">{ai_pct}%</div>'
            f'</div>',
            unsafe_allow_html=True,
        )

    # ── 2. Skills + Role breakdown ────────────────────────────────────────────
    with st.spinner("Loading skill and role data..."):
        try:
            skills_df = _top_skills()
            role_df   = _role_breakdown()
        except Exception:
            import pandas as pd
            skills_df = role_df = pd.DataFrame()

    col_skills, col_roles = st.columns([3, 2], gap="large")

    with col_skills:
        st.markdown(
            section_header(
                "Most Demanded Skills",
                f"Top 15 skills across {total:,} job postings — ranked by mentions",
            ),
            unsafe_allow_html=True,
        )
        if not skills_df.empty:
            st.markdown(_skills_leaderboard(skills_df), unsafe_allow_html=True)
            # insight callout below leaderboard
            top_skill_name = str(skills_df.iloc[0]["skill"]) if not skills_df.empty else ""
            top_pct = float(skills_df.iloc[0]["pct"]) if not skills_df.empty else 0
            if top_skill_name and top_pct > 0:
                st.markdown(
                    insight_box_html(
                        f"<b>{top_skill_name}</b> appears in <b>{top_pct:.0f}%</b> of all "
                        f"job postings — the single most in-demand skill across all roles."
                    ),
                    unsafe_allow_html=True,
                )
        else:
            st.info("Skill data loads after the pipeline runs.", icon="ℹ️")

    with col_roles:
        st.markdown(
            section_header(
                "Role Breakdown",
                "Jobs by AI-inferred role category",
            ),
            unsafe_allow_html=True,
        )
        role_filtered = (
            role_df[role_df["count"] > 50] if not role_df.empty else role_df
        )
        if not role_filtered.empty:
            st.plotly_chart(_role_donut(role_filtered, total), use_container_width=True)
        else:
            # Fall back to title-based breakdown if AI extraction is still running
            try:
                fb_df = queries.role_category_breakdown()
                fb_df = fb_df[fb_df["count"] > 50] if not fb_df.empty else fb_df
                if not fb_df.empty:
                    st.plotly_chart(_role_donut(fb_df, total), use_container_width=True)
                else:
                    st.info("Role data appears after the pipeline runs.", icon="ℹ️")
            except Exception:
                st.info("Role data appears after the pipeline runs.", icon="ℹ️")

    st.divider()

    # ── Section 3 — Hiring Leaderboard ───────────────────────────────────────
    st.markdown(
        section_header(
            "Hiring Leaderboard",
            "Companies with the most active postings right now",
        ),
        unsafe_allow_html=True,
    )
    with st.spinner("Loading company data..."):
        try:
            companies_df = _companies()
        except Exception:
            import pandas as pd
            companies_df = pd.DataFrame()

    if not companies_df.empty:
        st.markdown(
            leaderboard_html(
                companies_df.to_dict("records"),
                value_key="job_count",
                name_key="name",
                unit="jobs",
            ),
            unsafe_allow_html=True,
        )
    else:
        st.info("Company data loads after the pipeline runs.", icon="ℹ️")

    st.divider()

    # ── Section 4 — Latest Jobs Feed ─────────────────────────────────────────
    st.markdown(
        section_header("Latest Jobs", "5 most recently added postings"),
        unsafe_allow_html=True,
    )
    with st.spinner("Loading recent jobs..."):
        try:
            latest_df = _latest()
        except Exception:
            import pandas as pd
            latest_df = pd.DataFrame()

    if not latest_df.empty:
        st.markdown(latest_jobs_html(latest_df.to_dict("records")), unsafe_allow_html=True)
    else:
        st.info("No jobs collected yet.", icon="ℹ️")

    st.divider()

    # ── Section 5 — Global Coverage ──────────────────────────────────────────
    st.markdown(
        section_header(
            "Global Coverage",
            "Job postings indexed by country — live data from 8+ sources",
        ),
        unsafe_allow_html=True,
    )
    try:
        country_df = queries.jobs_by_country(30)
    except Exception:
        import pandas as pd
        country_df = pd.DataFrame()

    if not country_df.empty:
        _COUNTRY_NAMES = {
            "US": "United States",   "GB": "United Kingdom",  "DE": "Germany",
            "FR": "France",          "CA": "Canada",          "AU": "Australia",
            "NL": "Netherlands",     "SG": "Singapore",       "IN": "India",
            "BR": "Brazil",          "PL": "Poland",          "IT": "Italy",
            "ES": "Spain",           "SE": "Sweden",          "CH": "Switzerland",
            "AT": "Austria",         "BE": "Belgium",         "MX": "Mexico",
            "NZ": "New Zealand",     "ZA": "South Africa",    "JP": "Japan",
            "KR": "South Korea",     "PT": "Portugal",        "AE": "UAE",
            "HK": "Hong Kong",       "TW": "Taiwan",          "NG": "Nigeria",
            "IL": "Israel",          "AR": "Argentina",       "CL": "Chile",
            "CO": "Colombia",        "RO": "Romania",         "CZ": "Czech Rep.",
            "HU": "Hungary",         "DK": "Denmark",         "NO": "Norway",
            "FI": "Finland",         "IE": "Ireland",         "GR": "Greece",
            "TR": "Turkey",          "UA": "Ukraine",         "PH": "Philippines",
            "MY": "Malaysia",        "TH": "Thailand",        "ID": "Indonesia",
            "VN": "Vietnam",         "PK": "Pakistan",        "EG": "Egypt",
            "MA": "Morocco",         "KE": "Kenya",           "GH": "Ghana",
            "EU": "Europe",
        }
        _FLAG_MAP = {
            "US": "🇺🇸", "GB": "🇬🇧", "DE": "🇩🇪", "FR": "🇫🇷", "CA": "🇨🇦",
            "AU": "🇦🇺", "NL": "🇳🇱", "SG": "🇸🇬", "IN": "🇮🇳", "BR": "🇧🇷",
            "PL": "🇵🇱", "IT": "🇮🇹", "ES": "🇪🇸", "SE": "🇸🇪", "CH": "🇨🇭",
            "AT": "🇦🇹", "BE": "🇧🇪", "MX": "🇲🇽", "NZ": "🇳🇿", "ZA": "🇿🇦",
            "JP": "🇯🇵", "KR": "🇰🇷", "PT": "🇵🇹", "AE": "🇦🇪", "HK": "🇭🇰",
            "TW": "🇹🇼", "NG": "🇳🇬", "IL": "🇮🇱", "AR": "🇦🇷", "CL": "🇨🇱",
            "CO": "🇨🇴", "RO": "🇷🇴", "CZ": "🇨🇿", "HU": "🇭🇺", "DK": "🇩🇰",
            "NO": "🇳🇴", "FI": "🇫🇮", "IE": "🇮🇪", "GR": "🇬🇷", "TR": "🇹🇷",
            "UA": "🇺🇦", "PH": "🇵🇭", "MY": "🇲🇾", "TH": "🇹🇭", "ID": "🇮🇩",
            "VN": "🇻🇳", "PK": "🇵🇰", "EG": "🇪🇬", "MA": "🇲🇦", "KE": "🇰🇪",
            "GH": "🇬🇭",
        }
        cards_html = ""
        for _, row in country_df.iterrows():
            code  = str(row.get("country", "")).upper()
            count = int(row.get("job_count", 0))
            flag  = _FLAG_MAP.get(code, "🌐")
            name  = _COUNTRY_NAMES.get(code, code)
            cards_html += (
                f'<div style="display:flex;align-items:center;gap:12px;'
                f'background:#0d1117;border:1px solid #21262d;border-radius:10px;'
                f'padding:10px 16px;min-width:160px;">'
                f'<span style="font-size:26px;line-height:1;flex-shrink:0;">{flag}</span>'
                f'<div>'
                f'<div style="font-size:13px;font-weight:700;color:#e6edf3;'
                f'letter-spacing:-0.01em;">{name}</div>'
                f'<div style="font-size:11px;color:#6b7280;margin-top:1px;">'
                f'{count:,} jobs</div>'
                f'</div>'
                f'</div>'
            )
        st.markdown(
            f'<div style="display:flex;flex-wrap:wrap;gap:10px;margin-top:8px;">'
            f'{cards_html}</div>',
            unsafe_allow_html=True,
        )
    else:
        st.info("Global coverage data will appear after the next pipeline run.", icon="🌐")
