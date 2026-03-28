"""
Overview page — market snapshot.

Layout:
  1. Page header
  2. Insight cards row  ← narrative intelligence layer
  3. KPI metrics row (6 cols)
  4. Collection trend line
  5. Top Titles  |  Top Locations
  6. Company Leaderboard  (ranked HTML component)
  7. Seniority donut  |  Remote type donut
"""

import streamlit as st
import streamlit.components.v1 as components

from jobeai.analytics import queries
from jobeai.analytics.insights import market_insights
from jobeai.dashboard import theme
from jobeai.dashboard.theme import (
    AMBER, BG, BORDER, CARD, CYAN, GREEN, INDIGO, PURPLE, ROSE,
    TEXT_MUTED, TEXT_PRIMARY, TEXT_SECONDARY,
    latest_jobs_html, skill_leaderboard_html, section_header,
)

CACHE_TTL = 300


@st.cache_data(ttl=CACHE_TTL)
def _metrics():    return queries.overview_metrics()

@st.cache_data(ttl=CACHE_TTL)
def _trend():      return queries.jobs_over_time(30)

@st.cache_data(ttl=CACHE_TTL)
def _titles():     return queries.top_titles(15)

@st.cache_data(ttl=CACHE_TTL)
def _locations():  return queries.top_locations(12)

@st.cache_data(ttl=CACHE_TTL)
def _companies():  return queries.top_companies(10)

@st.cache_data(ttl=CACHE_TTL)
def _seniority():  return queries.seniority_breakdown()

@st.cache_data(ttl=CACHE_TTL)
def _remote():     return queries.remote_breakdown()

@st.cache_data(ttl=CACHE_TTL)
def _salaries():
    try:
        return queries.salary_by_title()
    except Exception:
        return __import__("pandas").DataFrame()

@st.cache_data(ttl=CACHE_TTL)
def _top_skills():
    try:
        return queries.top_skills(20)
    except Exception:
        return __import__("pandas").DataFrame()

@st.cache_data(ttl=CACHE_TTL)
def _latest_jobs():
    try:
        return queries.latest_jobs(5)
    except Exception:
        return __import__("pandas").DataFrame()


def _pct(part, total) -> str:
    if not total:
        return "—"
    return f"{int(part / total * 100)}%"


def _hero_counter(total_jobs: int, total_companies: int, remote_jobs: int) -> None:
    """Animated count-up hero using JS — rendered in an iframe component."""
    html = f"""
    <!DOCTYPE html>
    <html>
    <head>
    <style>
      body {{
        margin:0;padding:32px 16px 24px;
        background:{BG};
        font-family:Inter,-apple-system,BlinkMacSystemFont,sans-serif;
      }}
      .hero-label {{
        font-size:11px;color:{TEXT_MUTED};text-transform:uppercase;
        letter-spacing:0.14em;margin:0 0 18px;text-align:center;
      }}
      .counters {{
        display:flex;justify-content:center;gap:40px;flex-wrap:wrap;
      }}
      .stat {{ text-align:center;min-width:110px; }}
      .stat-value {{
        font-size:48px;font-weight:900;font-variant-numeric:tabular-nums;
        letter-spacing:-0.03em;line-height:1;margin:0;
      }}
      .stat-label {{
        font-size:11px;color:{TEXT_MUTED};text-transform:uppercase;
        letter-spacing:0.1em;margin-top:6px;
      }}
    </style>
    </head>
    <body>
      <p class="hero-label">Live Market Intelligence</p>
      <div class="counters">
        <div class="stat">
          <p id="cj" class="stat-value" style="color:{TEXT_PRIMARY};">0</p>
          <p class="stat-label">Jobs Indexed</p>
        </div>
        <div class="stat">
          <p id="cc" class="stat-value" style="color:{INDIGO};">0</p>
          <p class="stat-label">Companies</p>
        </div>
        <div class="stat">
          <p id="cs" class="stat-value" style="color:{CYAN};">0</p>
          <p class="stat-label">Data Sources</p>
        </div>
        <div class="stat">
          <p id="cr" class="stat-value" style="color:{GREEN};">0</p>
          <p class="stat-label">Remote Roles</p>
        </div>
      </div>
      <script>
        function countUp(id, target, duration) {{
          var el = document.getElementById(id);
          if (!el) return;
          var start = performance.now();
          function frame(now) {{
            var progress = Math.min((now - start) / duration, 1);
            var eased = 1 - Math.pow(1 - progress, 3);
            el.textContent = Math.floor(eased * target).toLocaleString();
            if (progress < 1) requestAnimationFrame(frame);
            else el.textContent = target.toLocaleString();
          }}
          requestAnimationFrame(frame);
        }}
        countUp('cj', {total_jobs},    1500);
        countUp('cc', {total_companies}, 1400);
        countUp('cs', 4,               800);
        countUp('cr', {remote_jobs},   1200);
      </script>
    </body>
    </html>
    """
    components.html(html, height=170, scrolling=False)


def _market_pulse(m: dict, skills_df, companies_df, trend_df) -> None:
    """Compact live-pulse strip above the insight cards."""
    week_new    = int(trend_df["new_jobs"].sum()) if not trend_df.empty else 0
    top_skill   = str(skills_df.iloc[0]["skill"])  if not skills_df.empty else "—"
    _co_name    = companies_df.iloc[0]["name"] if not companies_df.empty else None
    top_company = str(_co_name) if _co_name and str(_co_name).lower() not in ("none", "nan") else "—"
    remote_pct  = round(m.get("remote_jobs", 0) / max(m.get("total_jobs", 0), 1) * 100)

    st.markdown(
        f"""
        <div style="background:rgba(255,255,255,0.025);border:1px solid {BORDER};
                    border-radius:12px;padding:14px 20px;margin-bottom:20px;
                    display:flex;align-items:center;gap:20px;flex-wrap:wrap;">
            <div style="display:flex;align-items:center;gap:7px;flex-shrink:0;">
                <span style="width:8px;height:8px;border-radius:50%;
                             background:{GREEN};box-shadow:0 0 7px {GREEN};
                             display:inline-block;"></span>
                <span style="font-size:11px;font-weight:700;color:{TEXT_MUTED};
                             text-transform:uppercase;letter-spacing:0.1em;">Live Pulse</span>
            </div>
            <div style="display:flex;gap:28px;flex-wrap:wrap;">
                <div>
                    <span style="font-size:18px;font-weight:800;color:{TEXT_PRIMARY};
                                 font-variant-numeric:tabular-nums;">{week_new:,}</span>
                    <span style="font-size:11px;color:{TEXT_MUTED};margin-left:5px;">jobs / 7 days</span>
                </div>
                <div>
                    <span style="font-size:18px;font-weight:800;color:{CYAN};">{top_skill}</span>
                    <span style="font-size:11px;color:{TEXT_MUTED};margin-left:5px;">#1 skill</span>
                </div>
                <div>
                    <span style="font-size:18px;font-weight:800;color:{INDIGO};">{top_company}</span>
                    <span style="font-size:11px;color:{TEXT_MUTED};margin-left:5px;">top employer</span>
                </div>
                <div>
                    <span style="font-size:18px;font-weight:800;color:{GREEN};">{remote_pct}%</span>
                    <span style="font-size:11px;color:{TEXT_MUTED};margin-left:5px;">remote</span>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render():
    # ── Header ───────────────────────────────────────────────────────────────
    try:
        last_run = queries.last_collection_time()
    except Exception:
        last_run = "unknown"

    st.title("📊 Market Overview")
    st.caption(f"Real-time intelligence on the global tech job market · Updated {last_run}")
    st.divider()

    # ── Load data ─────────────────────────────────────────────────────────────
    try:
        m = _metrics()
    except Exception:
        st.error("Cannot connect to the database. Is PostgreSQL running?")
        return

    try:
        with st.spinner("Loading market data…"):
            titles_df    = _titles()
            companies_df = _companies()
            salaries_df  = _salaries()
            skills_df    = _top_skills()
            trend_df     = _trend()
    except Exception:
        st.error("Failed to load chart data. Is PostgreSQL running?")
        return
    total = max(m.get("total_jobs", 0), 1)

    # ── Animated hero counter ─────────────────────────────────────────────────
    _hero_counter(
        m.get("total_jobs", 0),
        m.get("total_companies", 0),
        m.get("remote_jobs", 0),
    )

    # ── Market Pulse strip ────────────────────────────────────────────────────
    try:
        _market_pulse(m, skills_df, companies_df, trend_df)
    except Exception:
        pass  # pulse strip is non-critical; skip silently if data is missing

    # ── Insight cards ─────────────────────────────────────────────────────────
    cards = market_insights(m, titles_df, companies_df, salaries_df)
    if cards:
        cols = st.columns(len(cards))
        for col, card in zip(cols, cards):
            with col:
                st.markdown(
                    theme.insight_card(
                        icon=card["icon"],
                        label=card["label"],
                        headline=card["headline"],
                        body=card["body"],
                        accent=card["accent"],
                        soft=card["soft"],
                    ),
                    unsafe_allow_html=True,
                )
        st.divider()

    # ── KPI row ───────────────────────────────────────────────────────────────
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total Jobs", f"{m.get('total_jobs', 0):,}",
              delta=f"{m.get('us_jobs', 0):,} US · {m.get('uk_jobs', 0):,} UK",
              delta_color="off")
    c2.metric("Companies", f"{m.get('total_companies', 0):,}")
    c3.metric("Salary Data", f"{m.get('jobs_with_salary', 0):,}",
              delta=_pct(m.get("jobs_with_salary", 0), total), delta_color="off",
              help="Jobs that disclose salary range")
    c4.metric("Remote Roles", f"{m.get('remote_jobs', 0):,}",
              delta=_pct(m.get("remote_jobs", 0), total), delta_color="off")

    # ── AI extraction progress banner ─────────────────────────────────────────
    try:
        from jobeai.analytics.queries import extraction_progress
        ext = extraction_progress()
        done_pct = round(int(ext.get("done", 0)) / max(int(ext.get("total", 1)), 1) * 100)
        if done_pct < 95:
            pending_n = int(ext.get("pending", 0))
            st.markdown(
                f"""
                <div style="background:{AMBER}10;border:1px solid {AMBER}40;
                            border-radius:10px;padding:12px 18px;margin:12px 0;
                            display:flex;align-items:center;gap:12px;flex-wrap:wrap;">
                    <span style="font-size:16px;">\u26a1</span>
                    <div style="flex:1;">
                        <p style="font-size:13px;font-weight:600;color:{TEXT_PRIMARY};margin:0 0 2px;">
                            AI analysis {done_pct}% complete</p>
                        <p style="font-size:12px;color:{TEXT_MUTED};margin:0;">
                            {pending_n:,} jobs pending extraction &mdash; run
                            <code style="background:rgba(0,0,0,.4);padding:1px 6px;
                                        border-radius:4px;font-size:11px;">
                                python run_pipeline.py --skip-ingest</code>
                            to unlock full role &amp; skill charts</p>
                    </div>
                    <div style="height:6px;width:160px;background:{BORDER};border-radius:3px;flex-shrink:0;">
                        <div style="height:6px;width:{done_pct}%;background:{AMBER};
                                    border-radius:3px;"></div>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
    except Exception:
        pass

    # ── Collection trend ──────────────────────────────────────────────────────
    st.markdown(
        theme.section_header("Collection Trend", "New jobs collected per day — last 30 days"),
        unsafe_allow_html=True,
    )
    if not trend_df.empty and len(trend_df) > 1:
        st.plotly_chart(
            theme.line_chart(trend_df, "day", "new_jobs", height=200),
            use_container_width=True,
        )
        st.caption("Daily ingestion volume — last 30 days.")
    else:
        st.info("No data yet — run the ingestion pipeline to populate this chart.", icon="ℹ️")

    st.divider()

    # ── Top Titles + Top Locations ────────────────────────────────────────────
    col_left, col_right = st.columns(2)

    with col_left:
        st.markdown(
            theme.section_header("Top Job Titles", "Most frequently posted roles"),
            unsafe_allow_html=True,
        )
        if not titles_df.empty:
            st.plotly_chart(
                theme.hbar(titles_df, "count", "title", color=theme.INDIGO, height=360),
                use_container_width=True,
            )
            st.caption("Most frequently posted roles across all sources.")
        else:
            st.info("No data yet — run the ingestion pipeline to populate this chart.", icon="ℹ️")

    with col_right:
        st.markdown(
            theme.section_header("Top Locations", "Where the jobs are"),
            unsafe_allow_html=True,
        )
        loc_df = _locations()
        if not loc_df.empty:
            st.plotly_chart(
                theme.hbar(loc_df, "count", "location", color=theme.CYAN, height=360),
                use_container_width=True,
            )
            st.caption("Cities and regions with the most active postings.")
        else:
            st.info("No data yet — run the ingestion pipeline to populate this chart.", icon="ℹ️")

    st.divider()

    # ── Company Leaderboard ───────────────────────────────────────────────────
    st.markdown(
        theme.section_header("Hiring Leaderboard", "Companies with the most active postings"),
        unsafe_allow_html=True,
    )
    if not companies_df.empty:
        st.markdown(
            theme.leaderboard_html(
                companies_df.to_dict("records"),
                value_key="job_count",
                name_key="name",
                unit="jobs",
            ),
            unsafe_allow_html=True,
        )
    else:
        st.info("No data yet — run the ingestion pipeline to populate this chart.", icon="ℹ️")

    st.divider()

    # ── Seniority + Remote breakdowns ─────────────────────────────────────────
    col_left, col_right = st.columns(2)

    with col_left:
        st.markdown(
            theme.section_header("Seniority Distribution"),
            unsafe_allow_html=True,
        )
        sen_df = _seniority()
        # Filter out "unspecified" if it drowns out real data
        sen_filtered = sen_df[sen_df["seniority"] != "unspecified"]
        target = sen_filtered if not sen_filtered.empty else sen_df
        if not target.empty:
            st.plotly_chart(
                theme.donut_chart(target, "seniority", "count"),
                use_container_width=True,
            )
            st.caption("Distribution of seniority levels across all jobs.")
        else:
            st.info("Seniority data will appear after the next pipeline run.", icon="ℹ️")

    with col_right:
        st.markdown(
            theme.section_header("Work Mode Breakdown"),
            unsafe_allow_html=True,
        )
        rem_df = _remote()
        rem_filtered = rem_df[rem_df["remote_type"] != "unspecified"]
        target = rem_filtered if not rem_filtered.empty else rem_df
        if not target.empty:
            st.plotly_chart(
                theme.donut_chart(target, "remote_type", "count"),
                use_container_width=True,
            )
            st.caption("Remote / hybrid / onsite split across all postings.")
        else:
            st.info("Remote type data will appear after the next pipeline run.", icon="ℹ️")

    st.divider()

    # ── Skill Demand Leaderboard + Latest Jobs Feed ───────────────────────────
    col_skills, col_feed = st.columns([3, 2], gap="large")

    with col_skills:
        st.markdown(
            section_header(
                "Skill Demand Leaderboard",
                "Top 20 skills ranked by market demand — with simulated trend direction",
            ),
            unsafe_allow_html=True,
        )
        if not skills_df.empty:
            rows = skills_df.to_dict("records")
            max_count = int(skills_df["job_count"].max())
            st.markdown(
                f'<div style="overflow-x:auto;">{skill_leaderboard_html(rows, max_count)}</div>',
                unsafe_allow_html=True,
            )
        else:
            st.info("Skill data will appear after the pipeline runs.", icon="ℹ️")

    with col_feed:
        st.markdown(
            section_header(
                "Latest Jobs Feed",
                "5 most recently added postings",
            ),
            unsafe_allow_html=True,
        )
        latest_df = _latest_jobs()
        if not latest_df.empty:
            st.markdown(
                latest_jobs_html(latest_df.to_dict("records")),
                unsafe_allow_html=True,
            )
        else:
            st.info("No jobs collected yet.", icon="ℹ️")
