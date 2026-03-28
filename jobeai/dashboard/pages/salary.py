"""
Salary Insights page.

Layout:
  1. Page header
  2. KPI strip  (avg mid salary, coverage %, top role, top pay ceiling)
  3. Salary range bands chart  (min → max per role)
  4. Histogram  |  Country comparison
  5. Full sortable salary table
"""

import pandas as pd
import streamlit as st

from jobeai.dashboard.utils import safe_int

from jobeai.analytics import queries
from jobeai.dashboard import theme

CACHE_TTL = 300


@st.cache_data(ttl=CACHE_TTL)
def _salaries():   return queries.salary_by_title(min_postings=1)

@st.cache_data(ttl=CACHE_TTL)
def _country():    return queries.salary_by_country()

@st.cache_data(ttl=CACHE_TTL)
def _histogram():  return queries.salary_histogram()

@st.cache_data(ttl=CACHE_TTL)
def _metrics():    return queries.overview_metrics()


def render():
    st.title("💰 Salary Insights")
    st.caption("Compensation ranges extracted from real job postings")
    st.divider()

    with st.spinner("Loading salary data…"):
        try:
            df = _salaries()
            m  = _metrics()
        except Exception:
            st.error("Could not load salary data. Is PostgreSQL running?")
            return

    coverage_pct = round(m.get("jobs_with_salary", 0) / max(m.get("total_jobs", 0), 1) * 100, 1)

    if df.empty:
        st.info(
            "Not enough salary data yet. Run the pipeline a few more times — "
            "Adzuna postings often include salary bands.",
            icon="ℹ️",
        )
    else:
        st.caption("ℹ️ Showing all available salary data")

        # ── KPI row ───────────────────────────────────────────────────────────
        avg_mid     = safe_int(df["avg_mid"].mean()) if "avg_mid" in df.columns else 0
        top_role    = str(df.iloc[0]["title"] or "Unknown")
        top_ceiling = safe_int(df.iloc[0]["avg_max"])

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Avg Mid Salary",   f"${avg_mid:,}",
                  help="Average of (min+max)/2 across all roles with salary data")
        c2.metric("Salary Coverage",  f"{coverage_pct}%",
                  help="Percentage of job postings that include a salary range")
        c3.metric("Highest-Paid Role", top_role)
        c4.metric("Top Pay Ceiling",   f"${top_ceiling:,}")

        st.divider()

        # ── Salary range bands chart ───────────────────────────────────────────
        st.markdown(
            theme.section_header(
                "Salary Range by Role",
                "Each bar shows the avg min → avg max band. Hover for exact figures.",
            ),
            unsafe_allow_html=True,
        )
        st.plotly_chart(theme.salary_range_chart(df), use_container_width=True)
        st.caption("Average minimum and maximum salary per role — based on disclosed ranges.")

        st.divider()

        # ── Histogram + Country comparison ────────────────────────────────────
        col_left, col_right = st.columns(2)

        with col_left:
            st.markdown(
                theme.section_header("Salary Distribution", "Mid-point salary buckets ($10k bands)"),
                unsafe_allow_html=True,
            )
            hist_df = _histogram()
            if not hist_df.empty:
                st.plotly_chart(
                    theme.histogram_chart(hist_df, "bucket", "count", color=theme.INDIGO),
                    use_container_width=True,
                )
                st.caption("Mid-point salary distribution across all postings with disclosed pay.")
            else:
                st.info("No data yet — run the ingestion pipeline to populate this chart.", icon="ℹ️")

        with col_right:
            st.markdown(
                theme.section_header("By Country", "Average max salary per market"),
                unsafe_allow_html=True,
            )
            country_df = _country()
            if not country_df.empty:
                st.plotly_chart(
                    theme.hbar(country_df, "avg_max", "country", color=theme.GREEN, height=260),
                    use_container_width=True,
                )
                st.caption("Average maximum salary by country of the posting company.")
            else:
                st.info("No data yet — run the ingestion pipeline to populate this chart.", icon="ℹ️")

        st.divider()

        # ── Detailed table ─────────────────────────────────────────────────────
        st.markdown(
            theme.section_header("Full Salary Table", "All roles sorted by avg max salary"),
            unsafe_allow_html=True,
        )

        def _fmt_sal(x) -> str:
            return f"${int(x):,}" if pd.notna(x) and float(x) > 0 else "—"

        display = df.copy()
        display["avg_min"] = display["avg_min"].apply(_fmt_sal)
        display["avg_max"] = display["avg_max"].apply(_fmt_sal)
        if "avg_mid" in display.columns:
            display["avg_mid"] = display["avg_mid"].apply(_fmt_sal)

        rename = {"title": "Role", "avg_min": "Avg Min", "avg_max": "Avg Max",
                  "avg_mid": "Avg Mid", "postings": "# Postings"}
        display.rename(columns=rename, inplace=True)
        st.dataframe(display, use_container_width=True, hide_index=True)

        st.caption(
            f"Based on {m.get('jobs_with_salary', 0):,} postings with disclosed salaries "
            f"({coverage_pct}% of {m.get('total_jobs', 0):,} total)"
        )

        st.divider()

    # ── Salary calculator — always rendered ───────────────────────────────────
    st.markdown(
        theme.section_header(
            "\U0001f9ee Salary Calculator",
            "Estimate your market rate based on role and seniority",
        ),
        unsafe_allow_html=True,
    )

    if df.empty:
        st.info(
            "No salary data available yet to power the calculator. "
            "Run `python run_pipeline.py --source adzuna` to collect salary data.",
            icon="ℹ️",
        )
    else:
        with st.expander("Open calculator", expanded=True):
            calc_c1, calc_c2 = st.columns(2)
            with calc_c1:
                calc_role = st.selectbox(
                    "Base role", df["title"].tolist(), key="calc_role",
                )
            with calc_c2:
                calc_seniority = st.selectbox(
                    "Your level",
                    ["Junior (0-2 yrs)", "Mid-level (2-5 yrs)", "Senior (5-8 yrs)", "Lead / Principal (8+ yrs)"],
                    index=1,
                    key="calc_sen",
                )

            multipliers = {
                "Junior (0-2 yrs)":         0.70,
                "Mid-level (2-5 yrs)":       1.00,
                "Senior (5-8 yrs)":          1.25,
                "Lead / Principal (8+ yrs)": 1.45,
            }
            mult = multipliers[calc_seniority]
            base_rows = df[df["title"] == calc_role]

            if not base_rows.empty:
                row      = base_rows.iloc[0]
                est_min  = int((row.get("avg_min") or 0) * mult)
                est_max  = int((row.get("avg_max") or 0) * mult)
                est_mid  = int((row.get("avg_mid") or 0) * mult)
                postings = int(row.get("postings") or 0)

                from jobeai.dashboard.theme import (
                    BORDER, CARD, GREEN, AMBER, CYAN, INDIGO,
                    TEXT_MUTED, TEXT_PRIMARY,
                )

                fill_pct = min(int((est_mid / max(est_max, 1)) * 100), 100)
                st.markdown(
                    f"""
                    <div style="background:{CARD};border:1px solid {BORDER};
                                border-radius:14px;padding:24px 28px;margin-top:8px;">
                        <p style="font-size:12px;color:{TEXT_MUTED};margin:0 0 6px;
                                   text-transform:uppercase;letter-spacing:0.1em;">
                            Estimated Range for {calc_role} &nbsp;&middot;&nbsp; {calc_seniority}</p>
                        <div style="display:flex;align-items:baseline;gap:10px;margin-bottom:16px;">
                            <span style="font-size:36px;font-weight:900;color:{GREEN};
                                         font-variant-numeric:tabular-nums;letter-spacing:-0.02em;">
                                ${est_min:,}</span>
                            <span style="font-size:22px;color:{TEXT_MUTED};font-weight:500;">&ndash;</span>
                            <span style="font-size:36px;font-weight:900;color:{GREEN};
                                         font-variant-numeric:tabular-nums;letter-spacing:-0.02em;">
                                ${est_max:,}</span>
                        </div>
                        <div style="height:8px;background:{BORDER};border-radius:4px;margin-bottom:12px;">
                            <div style="height:8px;width:{fill_pct}%;
                                        background:linear-gradient(90deg,{INDIGO},{GREEN});
                                        border-radius:4px;transition:width 0.4s;"></div>
                        </div>
                        <div style="display:flex;gap:20px;">
                            <div>
                                <p style="font-size:18px;font-weight:700;color:{CYAN};margin:0;
                                           font-variant-numeric:tabular-nums;">${est_mid:,}</p>
                                <p style="font-size:11px;color:{TEXT_MUTED};margin:2px 0 0;
                                           text-transform:uppercase;letter-spacing:0.07em;">Mid-point</p>
                            </div>
                            <div>
                                <p style="font-size:18px;font-weight:700;color:{AMBER};margin:0;">
                                    {postings}</p>
                                <p style="font-size:11px;color:{TEXT_MUTED};margin:2px 0 0;
                                           text-transform:uppercase;letter-spacing:0.07em;">Postings</p>
                            </div>
                            <div>
                                <p style="font-size:18px;font-weight:700;color:{TEXT_PRIMARY};margin:0;">
                                    {int(mult * 100)}%</p>
                                <p style="font-size:11px;color:{TEXT_MUTED};margin:2px 0 0;
                                           text-transform:uppercase;letter-spacing:0.07em;">Of base rate</p>
                            </div>
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            else:
                st.info("No salary data available for this role yet.", icon="ℹ️")

        st.caption(
            "Estimates apply seniority multipliers to base salary data from job postings. "
            "Actual compensation varies by company, location, and negotiation."
        )
