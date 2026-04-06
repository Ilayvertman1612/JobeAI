"""
Company Intelligence page — who is hiring the most right now?

Layout:
  1. Page header + KPI strip
  2. Top companies ranked table
  3. Company cards (top 10) with remote-friendliness score
"""

import pandas as pd
import streamlit as st

from jobeai.analytics import queries
from jobeai.dashboard import theme
from jobeai.dashboard.theme import (
    BORDER, CARD, GREEN, INDIGO, TEXT_MUTED, TEXT_PRIMARY, TEXT_SECONDARY,
    company_card_html, leaderboard_html, page_header, section_header,
)

CACHE_TTL = 300


@st.cache_data(ttl=CACHE_TTL)
def _companies():
    try:
        return queries.company_details(15)
    except Exception:
        return pd.DataFrame()


@st.cache_data(ttl=CACHE_TTL)
def _metrics():
    try:
        return queries.overview_metrics()
    except Exception:
        return {}


def render() -> None:
    try:
        _render_inner()
    except Exception as exc:
        st.error("Company Intelligence failed to load.")
        with st.expander("Technical details"):
            st.code(str(exc))
        if st.button("\U0001f504 Retry"):
            st.cache_data.clear()
            st.rerun()


def _render_inner() -> None:
    st.title("🏢 Company Intelligence")
    st.caption("Who is hiring the most — ranked by job count, salary, and remote-friendliness")
    st.divider()

    with st.spinner("Loading company data…"):
        try:
            df = _companies()
            m  = _metrics()
        except Exception:
            st.error("Could not load company data. Is PostgreSQL running?")
            return

    if df.empty:
        st.info("No company data yet. Run the ingestion pipeline first.", icon="ℹ️")
        return

    # ── KPI strip ─────────────────────────────────────────────────────────────
    top_co      = df.iloc[0]["name"]
    top_jobs    = int(df.iloc[0]["job_count"])
    total_cos   = int(m.get("total_companies", len(df)))
    total_jobs  = int(m.get("total_jobs", df["job_count"].sum()))

    avg_sal     = df["avg_salary"].dropna()
    avg_sal_val = int(avg_sal.mean()) if not avg_sal.empty else 0

    remote_pcts = df["remote_pct"].dropna()
    avg_remote  = round(float(remote_pcts.mean())) if not remote_pcts.empty else 0

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Companies Hiring",    f"{total_cos:,}")
    c2.metric("Top Recruiter",       top_co,
              delta=f"{top_jobs} open roles", delta_color="off")
    c3.metric("Avg Salary (top cos)", f"${avg_sal_val:,}" if avg_sal_val else "N/A",
              help="Average mid salary across top 15 companies")
    c4.metric("Avg Remote-Friendly", f"{avg_remote}%",
              help="% of roles that are remote or hybrid across top companies")

    st.divider()

    # ── Leaderboard ───────────────────────────────────────────────────────────
    st.markdown(
        section_header("Hiring Leaderboard", "Ranked by number of active job postings"),
        unsafe_allow_html=True,
    )
    st.markdown(
        leaderboard_html(df.to_dict("records"), value_key="job_count",
                         name_key="name", unit="jobs"),
        unsafe_allow_html=True,
    )

    st.divider()

    # ── Full table ────────────────────────────────────────────────────────────
    st.markdown(
        section_header("Detailed Company Table", "Sortable — click column headers"),
        unsafe_allow_html=True,
    )

    display = df.copy()
    display["avg_salary"] = display["avg_salary"].apply(
        lambda x: f"${int(x):,}" if pd.notna(x) and float(x) > 0 else "—"
    )
    display["remote_pct"] = display["remote_pct"].apply(
        lambda x: f"{int(x)}%" if pd.notna(x) else "—"
    )
    rename = {
        "name":        "Company",
        "country":     "Country",
        "job_count":   "Open Roles",
        "avg_salary":  "Avg Mid Salary",
        "remote_count": "Remote Roles",
        "remote_pct":  "Remote %",
    }
    display.rename(columns=rename, inplace=True)
    st.dataframe(
        display[[c for c in rename.values() if c in display.columns]],
        use_container_width=True,
        hide_index=True,
    )

    st.divider()

    # ── Company cards ─────────────────────────────────────────────────────────
    st.markdown(
        section_header("Top 10 Company Profiles"),
        unsafe_allow_html=True,
    )

    for rank, (_, row) in enumerate(df.head(10).iterrows(), start=1):
        with st.container(border=False):
            card_col, btn_col = st.columns([6, 1])
            with card_col:
                st.markdown(company_card_html(row.to_dict(), rank), unsafe_allow_html=True)
            with btn_col:
                company_name = str(row.get("name", ""))
                if st.button("View →", key=f"cp_{rank}_{company_name}", use_container_width=True):
                    st.query_params["company"] = company_name
                    st.rerun()
