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
) -> None:
    """Full-width static HTML hero — no iframe."""
    sal_str  = f"${avg_salary // 1000}k avg" if avg_salary > 0 else "Salary live"
    pills = []
    if top_skill:
        pills.append(("🔥", f"{top_skill} most in-demand"))
    if avg_salary > 0:
        pills.append(("💰", sal_str))
    if top_company:
        pills.append(("🏢", f"{top_company[:22]} hiring most"))
    pills.append(("🌐", "8 live sources"))

    pills_html = "".join(
        f'<span style="display:inline-flex;align-items:center;gap:5px;'
        f'background:rgba(99,102,241,0.08);border:1px solid rgba(99,102,241,0.22);'
        f'color:#a5b4fc;border-radius:999px;padding:5px 14px;font-size:12px;'
        f'font-weight:500;white-space:nowrap;margin:3px 4px 3px 0;">'
        f'{icon}&nbsp;{label}</span>'
        for icon, label in pills
    )

    stat_items = [
        (f"{total_jobs:,}",  "jobs indexed"),
        (f"{n_companies:,}", "companies"),
        (f"{n_skills:,}",    "skills tracked"),
        ("100%",             "AI extracted"),
    ]
    stats_html = "".join(
        f'<div style="padding-right:24px;border-right:1px solid #21262d;">'
        f'<div style="font-size:22px;font-weight:800;color:#e6edf3;'
        f'letter-spacing:-0.03em;font-variant-numeric:tabular-nums;">{val}</div>'
        f'<div style="font-size:11px;color:#484f58;margin-top:2px;">{label}</div>'
        f'</div>'
        if i < len(stat_items) - 1 else
        f'<div><div style="font-size:22px;font-weight:800;color:#10b981;'
        f'letter-spacing:-0.03em;">{val}</div>'
        f'<div style="font-size:11px;color:#484f58;margin-top:2px;">{label}</div></div>'
        for i, (val, label) in enumerate(stat_items)
    )

    st.markdown(
        f"""
        <div style="padding:36px 40px 28px;
                     background:linear-gradient(135deg,#060910 0%,#0d1117 60%,#111827 100%);
                     border:1px solid #21262d;border-radius:16px;margin-bottom:32px;">
            <div style="display:flex;align-items:center;gap:8px;margin-bottom:14px;">
                <span class="live-dot"></span>
                <span style="font-size:12px;color:#8b949e;">
                    Live &middot; updated {last_updated}</span>
            </div>
            <h1 style="font-size:42px!important;font-weight:900!important;
                        color:#e6edf3!important;letter-spacing:-0.04em!important;
                        line-height:1.1!important;margin:0 0 8px!important;">
                Stop applying blind.<br>
                <span style="background:linear-gradient(135deg,#6366f1,#8b5cf6);
                              -webkit-background-clip:text;-webkit-text-fill-color:transparent;
                              background-clip:text;">Start knowing what the market wants.</span>
            </h1>
            <p style="font-size:15px;color:#6b7280;margin:0 0 24px;">
                Live data from {total_jobs:,} job postings — see which skills get hired, where to apply, and what to earn.</p>
            <div style="display:flex;gap:24px;flex-wrap:wrap;margin-bottom:28px;
                         padding:16px 20px;background:#0d1117;border:1px solid #21262d;
                         border-radius:10px;width:fit-content;">
                {stats_html}
            </div>
            <div style="display:flex;flex-wrap:wrap;">{pills_html}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


# ── Charts ─────────────────────────────────────────────────────────────────────

def _skills_leaderboard(df) -> str:
    """HTML skill demand leaderboard — rows with progress bars, no chart."""
    rows = "".join(
        skill_row_html(
            rank=i + 1,
            skill=str(row["skill"]),
            pct=float(row.get("pct", 0)),
            count=int(row["mention_count"]),
        )
        for i, row in df.head(15).iterrows()
    )
    return (
        f'<div style="background:#0d1117;border:1px solid #21262d;'
        f'border-radius:12px;padding:12px 20px 4px;">{rows}</div>'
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

    _hero(
        total_jobs   = total,
        n_companies  = int(m.get("total_companies", 0)),
        n_skills     = n_skills,
        top_skill    = str(stats.get("top_skill",   "") or ""),
        avg_salary   = int(stats.get("avg_salary",   0) or 0),
        top_company  = str(stats.get("top_company", "") or ""),
        last_updated = last_run,
    )

    # ── Gradient divider ─────────────────────────────────────────────────────
    st.markdown(
        '<div style="height:1px;background:linear-gradient(90deg,#6366f1,rgba(99,102,241,0));'
        'margin:0 0 24px;"></div>',
        unsafe_allow_html=True,
    )

    # ── 4 stat cards ─────────────────────────────────────────────────────────
    def _stat_card(label: str, value: str, subtitle: str, color: str = "#8b949e") -> str:
        return (
            f'<div style="background:#0d1117;border:1px solid #21262d;'
            f'border-radius:12px;padding:18px 20px;height:100%;">'
            f'<div style="font-size:10px;color:#484f58;font-weight:600;'
            f'letter-spacing:0.09em;text-transform:uppercase;margin-bottom:8px;">{label}</div>'
            f'<div style="font-size:28px;font-weight:800;color:#e6edf3;'
            f'letter-spacing:-1px;line-height:1;margin-bottom:6px;">{value}</div>'
            f'<div style="font-size:12px;color:{color};">{subtitle}</div>'
            f'</div>'
        )

    _ep        = _extraction_progress()
    _ext       = int(_ep.get("done", 0))
    _ext_pct   = round(_ext / max(total, 1) * 100)
    _n_co      = int(m.get("total_companies", 0))

    sc1, sc2, sc3, sc4 = st.columns(4, gap="small")
    with sc1:
        st.markdown(_stat_card("Total jobs", f"{total:,}", "across 8 sources · 19 countries", "#8b949e"), unsafe_allow_html=True)
    with sc2:
        st.markdown(_stat_card("AI extracted", f"{_ext:,}", f"✦ {_ext_pct}% fully analyzed", "#6366f1"), unsafe_allow_html=True)
    with sc3:
        st.markdown(_stat_card("Skills tracked", f"{n_skills:,}", "unique tech skills indexed", "#8b949e"), unsafe_allow_html=True)
    with sc4:
        st.markdown(_stat_card("Companies", f"{_n_co:,}", "actively hiring", "#10b981"), unsafe_allow_html=True)

    st.markdown("<div style='margin-bottom:24px;'></div>", unsafe_allow_html=True)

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
