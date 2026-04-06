"""
Data Pipeline Status page — transparency about what data we have and when it was collected.

Layout:
  1. Page header + KPI strip
  2. Source freshness table
  3. AI extraction progress bar
  4. Database health metrics
  5. About our data
"""

from __future__ import annotations

import datetime

import pandas as pd
import streamlit as st
from sqlalchemy import text

from jobeai.analytics import queries
from jobeai.dashboard.theme import (
    AMBER, BORDER, CARD, CYAN, GREEN, INDIGO, PURPLE,
    TEXT_MUTED, TEXT_PRIMARY, TEXT_SECONDARY,
    section_header,
)
from jobeai.db.session import get_engine

CACHE_TTL = 120  # 2-minute cache — status page should be relatively fresh

# ── Colours for status badges ─────────────────────────────────────────────────
_FRESH  = GREEN   # < 24 h
_AGING  = AMBER   # 24 h – 72 h
_STALE  = "#ef4444"  # > 72 h or never


def _badge(label: str, color: str) -> str:
    return (
        f'<span style="display:inline-block;padding:2px 10px;border-radius:12px;'
        f'font-size:11px;font-weight:600;letter-spacing:0.04em;'
        f'background:{color}22;color:{color};border:1px solid {color}44;">'
        f'{label}</span>'
    )


# ── DB queries ────────────────────────────────────────────────────────────────

@st.cache_data(ttl=CACHE_TTL)
def _source_freshness() -> pd.DataFrame:
    sql = text("""
        SELECT
            source,
            COUNT(*)                       AS job_count,
            MAX(collected_at)              AS last_fetched,
            MIN(collected_at)              AS first_fetched
        FROM jobs
        GROUP BY source
        ORDER BY job_count DESC
    """)
    try:
        with get_engine().connect() as conn:
            df = pd.read_sql(sql, conn)
        now = datetime.datetime.now(datetime.timezone.utc)
        df["hours_ago"] = df["last_fetched"].apply(
            lambda t: (now - t.replace(tzinfo=datetime.timezone.utc)).total_seconds() / 3600
            if pd.notna(t) else float("inf")
        )
        df["status"] = df["hours_ago"].apply(
            lambda h: "Fresh"  if h < 24   else
                      "Aging"  if h < 72   else
                      "Stale"
        )
        df["status_color"] = df["status"].map(
            {"Fresh": _FRESH, "Aging": _AGING, "Stale": _STALE}
        )
        df["last_fetched_str"] = df["last_fetched"].apply(
            lambda t: t.strftime("%b %d, %H:%M UTC") if pd.notna(t) else "Never"
        )
        return df
    except Exception:
        return pd.DataFrame()


@st.cache_data(ttl=CACHE_TTL)
def _db_health() -> dict:
    sql = text("""
        SELECT
            COUNT(*)                                                          AS total,
            COUNT(*) FILTER (
                WHERE (salary_min IS NOT NULL AND salary_min > 0)
                   OR (salary_max IS NOT NULL AND salary_max > 0)
            )                                                                 AS with_salary,
            COUNT(*) FILTER (WHERE role_category IS NOT NULL)                AS with_category,
            COUNT(*) FILTER (WHERE extraction_status = 'done')               AS ai_extracted,
            COUNT(*) FILTER (WHERE extraction_status = 'pending')            AS ai_pending,
            COUNT(*) FILTER (WHERE extraction_status = 'failed')             AS ai_failed,
            COUNT(DISTINCT source_url) FILTER (WHERE source_url IS NOT NULL) AS unique_urls
        FROM jobs
    """)
    skills_sql = text("""
        SELECT COUNT(DISTINCT j.id) AS jobs_with_skills
        FROM jobs j
        JOIN job_skills js ON js.job_id = j.id
    """)
    try:
        with get_engine().connect() as conn:
            row   = conn.execute(sql).mappings().one()
            skills_row = conn.execute(skills_sql).mappings().one()
        result = dict(row)
        result["with_skills"] = int(skills_row["jobs_with_skills"])
        total  = max(int(result["total"]), 1)
        result["salary_pct"]   = round(int(result["with_salary"]) / total * 100)
        result["category_pct"] = round(int(result["with_category"]) / total * 100)
        result["skills_pct"]   = round(int(result["with_skills"]) / total * 100)
        result["ai_pct"]       = round(int(result["ai_extracted"]) / total * 100)
        # Duplicate rate: (total - unique_urls) / total
        unique_urls = int(result["unique_urls"])
        result["dup_pct"] = max(0, round((total - unique_urls) / total * 100))
        return result
    except Exception:
        return {}


# ── Page ──────────────────────────────────────────────────────────────────────

def render() -> None:
    try:
        _render_inner()
    except Exception as exc:
        st.error("Data Pipeline Status failed to load.")
        with st.expander("Technical details"):
            st.code(str(exc))
        if st.button("\U0001f504 Retry"):
            st.cache_data.clear()
            st.rerun()


def _render_inner() -> None:
    st.title("🔧 Data Pipeline Status")
    st.caption("Live transparency into our data collection, AI enrichment, and database health")
    st.divider()

    with st.spinner("Loading pipeline status…"):
        freshness = _source_freshness()
        health    = _db_health()

    if health:
        total      = int(health.get("total", 0))
        n_sources  = len(freshness)
        fresh_srcs = int((freshness["status"] == "Fresh").sum()) if not freshness.empty else 0
        ai_pct     = health.get("ai_pct", 0)

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Total Jobs",          f"{total:,}")
        c2.metric("Active Sources",      f"{n_sources}",
                  delta=f"{fresh_srcs} fresh", delta_color="off")
        c3.metric("AI Extraction",       f"{ai_pct}%",
                  help="% of jobs with AI-extracted structured data")
        c4.metric("Duplicate Rate",      f"{health.get('dup_pct', 0)}%",
                  help="Jobs sharing a source URL (lower is better)")

        st.divider()

    # ── Section 1: Source freshness ───────────────────────────────────────────
    st.markdown(
        section_header("Source Freshness", "When was each data source last collected?"),
        unsafe_allow_html=True,
    )

    if freshness.empty:
        st.info("No ingestion data yet. Run the pipeline first.", icon="ℹ️")
    else:
        source_labels = {
            "adzuna":    ("Adzuna",     "🌍"),
            "remotive":  ("Remotive",   "🌐"),
            "themuse":   ("The Muse",   "✨"),
            "reed":      ("Reed.co.uk", "🇬🇧"),
            "arbeitnow": ("Arbeitnow",  "🇩🇪"),
            "remoteok":  ("RemoteOK",   "💻"),
            "himalayas": ("Himalayas",  "🏔️"),
            "greenhouse":("Greenhouse", "🌿"),
        }

        rows_html = ""
        for _, row in freshness.iterrows():
            src_key  = str(row["source"])
            name, icon = source_labels.get(src_key, (src_key.title(), "📡"))
            status   = row["status"]
            color    = row["status_color"]
            badge    = _badge(status, color)
            jobs_str = f"{int(row['job_count']):,}"
            last_str = row["last_fetched_str"]

            # progress bar width = proportion of total jobs
            total_jobs = int(freshness["job_count"].sum()) or 1
            bar_pct    = round(int(row["job_count"]) / total_jobs * 100)

            rows_html += f"""
            <div style="display:grid;grid-template-columns:200px 1fr 100px 160px 90px;
                         align-items:center;gap:12px;padding:12px 16px;
                         border-bottom:1px solid {BORDER};">
                <div style="font-size:13px;font-weight:600;color:{TEXT_PRIMARY};">
                    {icon} {name}
                </div>
                <div style="display:flex;align-items:center;gap:8px;">
                    <div style="flex:1;height:6px;background:{BORDER};border-radius:3px;">
                        <div style="height:6px;width:{bar_pct}%;
                                    background:linear-gradient(90deg,{INDIGO},{CYAN});
                                    border-radius:3px;"></div>
                    </div>
                    <span style="font-size:11px;color:{TEXT_MUTED};min-width:34px;">{bar_pct}%</span>
                </div>
                <div style="font-size:13px;font-weight:600;color:{CYAN};
                             text-align:right;font-variant-numeric:tabular-nums;">
                    {jobs_str}
                </div>
                <div style="font-size:12px;color:{TEXT_MUTED};">{last_str}</div>
                <div>{badge}</div>
            </div>"""

        # Header row
        header_html = f"""
        <div style="display:grid;grid-template-columns:200px 1fr 100px 160px 90px;
                     gap:12px;padding:8px 16px 6px;
                     border-bottom:2px solid {BORDER};">
            <span style="font-size:10px;font-weight:700;color:{TEXT_MUTED};
                          text-transform:uppercase;letter-spacing:0.07em;">Source</span>
            <span style="font-size:10px;font-weight:700;color:{TEXT_MUTED};
                          text-transform:uppercase;letter-spacing:0.07em;">Share</span>
            <span style="font-size:10px;font-weight:700;color:{TEXT_MUTED};
                          text-transform:uppercase;letter-spacing:0.07em;text-align:right;">Jobs</span>
            <span style="font-size:10px;font-weight:700;color:{TEXT_MUTED};
                          text-transform:uppercase;letter-spacing:0.07em;">Last Fetched</span>
            <span style="font-size:10px;font-weight:700;color:{TEXT_MUTED};
                          text-transform:uppercase;letter-spacing:0.07em;">Status</span>
        </div>"""

        st.markdown(
            f'<div style="background:{CARD};border:1px solid {BORDER};'
            f'border-radius:12px;overflow:hidden;">'
            f'{header_html}{rows_html}</div>',
            unsafe_allow_html=True,
        )

        # Legend
        st.markdown(
            f'<div style="display:flex;gap:16px;margin-top:8px;padding:0 4px;">'
            f'{_badge("Fresh",   _FRESH)} <span style="font-size:11px;color:{TEXT_MUTED};margin-top:2px;">collected &lt; 24 h ago</span>'
            f'&nbsp;&nbsp;'
            f'{_badge("Aging", _AGING)}  <span style="font-size:11px;color:{TEXT_MUTED};margin-top:2px;">24 – 72 h ago</span>'
            f'&nbsp;&nbsp;'
            f'{_badge("Stale", _STALE)}  <span style="font-size:11px;color:{TEXT_MUTED};margin-top:2px;">&gt; 72 h ago</span>'
            f'</div>',
            unsafe_allow_html=True,
        )

    st.divider()

    # ── Section 2: AI extraction progress ────────────────────────────────────
    st.markdown(
        section_header("AI Extraction Progress", "Structured data enrichment via OpenAI"),
        unsafe_allow_html=True,
    )

    if health:
        total      = int(health.get("total", 0))
        ai_done    = int(health.get("ai_extracted", 0))
        ai_pending = int(health.get("ai_pending", 0))
        ai_failed  = int(health.get("ai_failed", 0))
        ai_pct     = health.get("ai_pct", 0)

        col_bar, col_stats = st.columns([3, 1])
        with col_bar:
            st.markdown(
                f'<div style="margin:8px 0 4px;">'
                f'<div style="display:flex;justify-content:space-between;'
                f'margin-bottom:6px;">'
                f'<span style="font-size:13px;color:{TEXT_SECONDARY};">AI-extracted</span>'
                f'<span style="font-size:13px;font-weight:700;color:{PURPLE};">'
                f'{ai_done:,} / {total:,} ({ai_pct}%)</span>'
                f'</div>'
                f'<div style="height:10px;background:{BORDER};border-radius:5px;">'
                f'<div style="height:10px;width:{ai_pct}%;'
                f'background:linear-gradient(90deg,{PURPLE},{INDIGO});'
                f'border-radius:5px;transition:width 0.5s;"></div></div>'
                f'</div>',
                unsafe_allow_html=True,
            )

            if ai_pending > 0:
                st.markdown(
                    f'<p style="font-size:12px;color:{TEXT_MUTED};margin:8px 0 0;">'
                    f'To extract remaining <b style="color:{TEXT_PRIMARY};">{ai_pending:,}</b> jobs, run:</p>',
                    unsafe_allow_html=True,
                )
                st.code("python run_pipeline.py --extract", language="bash")

        with col_stats:
            st.markdown(
                f'<div style="background:{CARD};border:1px solid {BORDER};'
                f'border-radius:10px;padding:14px 16px;">'
                f'<p style="font-size:10px;font-weight:700;color:{TEXT_MUTED};'
                f'text-transform:uppercase;letter-spacing:0.07em;margin:0 0 10px;">Breakdown</p>'
                f'<div style="display:flex;flex-direction:column;gap:6px;">'
                f'<div style="display:flex;justify-content:space-between;">'
                f'<span style="font-size:12px;color:{GREEN};">Done</span>'
                f'<span style="font-size:12px;font-weight:700;color:{TEXT_PRIMARY};">{ai_done:,}</span>'
                f'</div>'
                f'<div style="display:flex;justify-content:space-between;">'
                f'<span style="font-size:12px;color:{AMBER};">Pending</span>'
                f'<span style="font-size:12px;font-weight:700;color:{TEXT_PRIMARY};">{ai_pending:,}</span>'
                f'</div>'
                f'<div style="display:flex;justify-content:space-between;">'
                f'<span style="font-size:12px;color:{_STALE};">Failed</span>'
                f'<span style="font-size:12px;font-weight:700;color:{TEXT_PRIMARY};">{ai_failed:,}</span>'
                f'</div>'
                f'</div></div>',
                unsafe_allow_html=True,
            )

    st.divider()

    # ── Section 3: Database health ────────────────────────────────────────────
    st.markdown(
        section_header("Database Health", "Data completeness across all collected jobs"),
        unsafe_allow_html=True,
    )

    if health:
        metrics = [
            ("Salary Data",     health.get("salary_pct",   0), CYAN,   "Jobs with at least one salary field"),
            ("Role Category",   health.get("category_pct", 0), INDIGO, "Jobs with AI-inferred role category"),
            ("Skills Linked",   health.get("skills_pct",   0), GREEN,  "Jobs with at least one extracted skill"),
            ("AI Extracted",    health.get("ai_pct",       0), PURPLE, "Full structured extraction complete"),
        ]

        for label, pct, color, tooltip in metrics:
            pct = int(pct)
            st.markdown(
                f'<div style="margin-bottom:12px;">'
                f'<div style="display:flex;justify-content:space-between;margin-bottom:4px;">'
                f'<span style="font-size:13px;color:{TEXT_SECONDARY};" title="{tooltip}">{label}</span>'
                f'<span style="font-size:13px;font-weight:700;color:{color};">{pct}%</span>'
                f'</div>'
                f'<div style="height:7px;background:{BORDER};border-radius:4px;">'
                f'<div style="height:7px;width:{pct}%;background:{color};'
                f'border-radius:4px;opacity:0.85;"></div></div>'
                f'</div>',
                unsafe_allow_html=True,
            )

        total     = int(health.get("total", 0))
        dup_pct   = health.get("dup_pct", 0)
        dup_color = GREEN if dup_pct < 5 else AMBER if dup_pct < 15 else _STALE

        st.markdown(
            f'<div style="margin-top:16px;padding:12px 16px;background:{CARD};'
            f'border:1px solid {BORDER};border-radius:10px;'
            f'display:flex;align-items:center;justify-content:space-between;">'
            f'<div>'
            f'<p style="font-size:13px;font-weight:600;color:{TEXT_PRIMARY};margin:0;">Duplicate rate</p>'
            f'<p style="font-size:12px;color:{TEXT_MUTED};margin:2px 0 0;">'
            f'Jobs sharing the same source URL — lower is better</p>'
            f'</div>'
            f'<span style="font-size:22px;font-weight:800;color:{dup_color};">{dup_pct}%</span>'
            f'</div>',
            unsafe_allow_html=True,
        )

    st.divider()

    # ── Section 4: About our data ─────────────────────────────────────────────
    st.markdown(
        section_header("About Our Data"),
        unsafe_allow_html=True,
    )

    st.markdown(
        f"""
        <div style="background:{CARD};border:1px solid {BORDER};border-radius:12px;
                     padding:20px 24px;line-height:1.75;">
            <p style="font-size:14px;color:{TEXT_SECONDARY};margin:0 0 12px;">
                JobeAI aggregates publicly available job listings from <b style="color:{TEXT_PRIMARY};">
                8 sources</b> — Adzuna, Remotive, The Muse, Reed, Arbeitnow, RemoteOK, Himalayas,
                and Greenhouse — covering roles primarily in tech, data, and product.
            </p>
            <p style="font-size:14px;color:{TEXT_SECONDARY};margin:0 0 12px;">
                All jobs are deduplicated by source URL. Salary data is shown exactly as provided
                by the originating job board — no normalisation beyond converting obvious ranges to
                min/max fields. Salaries are typically annual (USD or GBP) unless stated otherwise.
            </p>
            <p style="font-size:14px;color:{TEXT_SECONDARY};margin:0 0 12px;">
                AI extraction uses <b style="color:{TEXT_PRIMARY};">OpenAI GPT-4o-mini</b> to infer
                role category, seniority, required skills, and remote-friendliness from the raw job
                description. Extraction runs as a separate pipeline step and may lag live data by
                a few hours.
            </p>
            <p style="font-size:14px;color:{TEXT_SECONDARY};margin:0;">
                Data is refreshed on demand by running <code style="background:rgba(255,255,255,0.07);
                padding:2px 6px;border-radius:4px;font-size:12px;">python run_pipeline.py</code>.
                All timestamps are UTC. Collection timestamps reflect when a job entered
                our database, not when it was first posted.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )
