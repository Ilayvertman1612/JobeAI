"""
Weekly Digest page — curated market intelligence brief.

Shows top hiring signals, skill demand, and salary highlights
formatted as a scannable weekly brief with a newsletter CTA.
"""

import streamlit as st

from jobeai.analytics import queries
from jobeai.dashboard.theme import (
    AMBER, BORDER, CARD, CYAN, GREEN, INDIGO, PURPLE, ROSE,
    TEXT_MUTED, TEXT_PRIMARY, TEXT_SECONDARY,
    page_header, section_header,
)

CACHE_TTL = 300


@st.cache_data(ttl=CACHE_TTL)
def _metrics():
    return queries.overview_metrics()


@st.cache_data(ttl=CACHE_TTL)
def _top_skills():
    return queries.top_skills(10)


@st.cache_data(ttl=CACHE_TTL)
def _companies():
    return queries.top_companies(5)


@st.cache_data(ttl=CACHE_TTL)
def _salaries():
    try:
        return queries.salary_by_title()
    except Exception:
        return __import__("pandas").DataFrame()


@st.cache_data(ttl=CACHE_TTL)
def _trend():
    return queries.jobs_over_time(7)


def render() -> None:
    try:
        last_run = queries.last_collection_time()
    except Exception:
        last_run = "unknown"

    st.title("📬 Weekly Market Digest")
    st.caption(f"Curated intelligence brief on the global tech job market · Snapshot · {last_run}")
    st.divider()

    try:
        m = _metrics()
    except Exception:
        st.error("Cannot connect to the database.")
        return

    try:
        with st.spinner("Loading digest data…"):
            trend_df     = _trend()
            week_jobs    = int(trend_df["new_jobs"].sum()) if not trend_df.empty else 0
            skills_df    = _top_skills()
            top_skill    = skills_df.iloc[0]["skill"]      if not skills_df.empty else "\u2014"
            companies_df = _companies()
            salaries_df  = _salaries()
            avg_salary   = int(salaries_df["avg_mid"].mean()) if not salaries_df.empty else 0
    except Exception:
        st.error("Failed to load digest data. Is PostgreSQL running?")
        return

    # ── Hero banner ───────────────────────────────────────────────────────────
    stat_html = ""
    for color, val, label in [
        (TEXT_PRIMARY, f"{m['total_jobs']:,}",    "Total Jobs"),
        (INDIGO,       f"{m['total_companies']:,}", "Companies"),
        (GREEN,        f"${avg_salary:,}",          "Avg Mid Salary"),
        (CYAN,         "4",                          "Data Sources"),
    ]:
        stat_html += f"""
        <div style="background:rgba(255,255,255,0.04);border:1px solid {BORDER};
                    border-radius:10px;padding:14px 20px;">
            <p style="font-size:22px;font-weight:800;color:{color};margin:0;
                       font-variant-numeric:tabular-nums;">{val}</p>
            <p style="font-size:11px;color:{TEXT_MUTED};margin:2px 0 0;
                       text-transform:uppercase;letter-spacing:0.07em;">{label}</p>
        </div>"""

    st.markdown(
        f"""
        <div style="background:linear-gradient(135deg,{INDIGO}18,{CYAN}08);
                    border:1px solid {INDIGO}40;border-radius:16px;
                    padding:28px 32px;margin-bottom:24px;">
            <p style="font-size:11px;color:{TEXT_MUTED};margin:0 0 10px;
                       text-transform:uppercase;letter-spacing:0.1em;">This Week's Snapshot</p>
            <p style="font-size:20px;font-weight:700;color:{TEXT_PRIMARY};margin:0 0 20px;
                       line-height:1.5;">
                <span style="color:{INDIGO};">{week_jobs:,} new jobs</span> indexed &nbsp;&middot;&nbsp;
                <span style="color:{CYAN};">{top_skill}</span> tops skill demand &nbsp;&middot;&nbsp;
                avg salary <span style="color:{GREEN};">${avg_salary:,}</span>
            </p>
            <div style="display:flex;gap:12px;flex-wrap:wrap;">{stat_html}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # ── Two-column layout ─────────────────────────────────────────────────────
    col_left, col_right = st.columns(2, gap="large")

    with col_left:
        st.markdown(
            section_header("\U0001f525 Top Skills in Demand", "Most requested right now"),
            unsafe_allow_html=True,
        )
        if not skills_df.empty:
            palette = [INDIGO, CYAN, GREEN, AMBER, ROSE, PURPLE]
            max_count = int(skills_df["job_count"].max())
            for i, row in enumerate(skills_df.head(8).itertuples()):
                c = palette[i % len(palette)]
                pct = int(row.job_count / max_count * 100)
                st.markdown(
                    f"""
                    <div style="display:flex;align-items:center;gap:12px;margin-bottom:10px;">
                        <span style="font-size:13px;font-weight:700;color:{c};
                                     width:20px;text-align:right;flex-shrink:0;">{i+1}</span>
                        <div style="flex:1;">
                            <div style="display:flex;justify-content:space-between;margin-bottom:3px;">
                                <span style="font-size:13px;font-weight:600;color:{TEXT_PRIMARY};">
                                    {row.skill}</span>
                                <span style="font-size:12px;color:{TEXT_MUTED};">
                                    {int(row.job_count):,} jobs</span>
                            </div>
                            <div style="height:4px;background:{BORDER};border-radius:2px;">
                                <div style="height:4px;width:{pct}%;background:{c};
                                            border-radius:2px;"></div>
                            </div>
                        </div>
                    </div>""",
                    unsafe_allow_html=True,
                )

    with col_right:
        st.markdown(
            section_header("\U0001f3e2 Most Active Employers", "Top companies by postings"),
            unsafe_allow_html=True,
        )
        if not companies_df.empty:
            palette_co = [INDIGO, CYAN, GREEN, AMBER, ROSE]
            for i, row in enumerate(companies_df.itertuples()):
                c = palette_co[i % len(palette_co)]
                st.markdown(
                    f"""
                    <div style="background:{CARD};border:1px solid {BORDER};
                                border-radius:10px;padding:14px 16px;margin-bottom:8px;
                                display:flex;align-items:center;justify-content:space-between;">
                        <div style="display:flex;align-items:center;gap:12px;">
                            <div style="width:28px;height:28px;border-radius:8px;
                                        background:{c}20;border:1px solid {c}40;
                                        display:flex;align-items:center;justify-content:center;
                                        font-size:12px;font-weight:800;color:{c};">{i+1}</div>
                            <span style="font-size:14px;font-weight:600;color:{TEXT_PRIMARY};">
                                {row.name}</span>
                        </div>
                        <span style="font-size:13px;font-weight:700;color:{c};">
                            {int(row.job_count)} jobs</span>
                    </div>""",
                    unsafe_allow_html=True,
                )

    st.divider()

    # ── Salary spotlight ──────────────────────────────────────────────────────
    if not salaries_df.empty:
        st.markdown(
            section_header("\U0001f4b0 Salary Spotlight", "Best-compensated roles with disclosed ranges"),
            unsafe_allow_html=True,
        )
        cols = st.columns(3)
        for col, (_, row), c in zip(cols, salaries_df.head(3).iterrows(), [GREEN, CYAN, AMBER]):
            with col:
                st.markdown(
                    f"""
                    <div style="background:{CARD};border:1px solid {BORDER};
                                border-radius:12px;padding:20px;text-align:center;">
                        <p style="font-size:11px;color:{TEXT_MUTED};margin:0 0 8px;
                                   text-transform:uppercase;letter-spacing:0.08em;
                                   white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">
                            {row['title']}</p>
                        <p style="font-size:28px;font-weight:800;color:{c};margin:0;
                                   font-variant-numeric:tabular-nums;">${int(row['avg_mid']):,}</p>
                        <p style="font-size:11px;color:{TEXT_MUTED};margin:4px 0 0;">
                            avg mid &nbsp;&middot;&nbsp; {int(row.get('postings', 0))} postings</p>
                    </div>""",
                    unsafe_allow_html=True,
                )

    st.divider()

    # ── Newsletter CTA ────────────────────────────────────────────────────────
    st.markdown(
        section_header("\U0001f4e7 Get This Digest by Email", "Weekly brief delivered every Monday"),
        unsafe_allow_html=True,
    )
    col_e, col_b, _ = st.columns([2, 1, 3])
    with col_e:
        email = st.text_input(
            "Email", placeholder="you@example.com", label_visibility="collapsed"
        )
    with col_b:
        if st.button("Subscribe \u2192", type="primary", use_container_width=True):
            if email and "@" in email:
                st.success(f"\u2705 Subscribed! Digests will go to {email}")
            else:
                st.warning("Enter a valid email address.")
    st.caption("No spam \u00b7 Unsubscribe anytime \u00b7 Sent every Monday 9 AM UTC")
    st.caption("\u2139\ufe0f Demo only — email delivery is not yet wired up.")
