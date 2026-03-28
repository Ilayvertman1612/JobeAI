"""
Market Trends page — temporal and comparative intelligence.

Sections:
  1. Skill Velocity      — top 8 skills over a simulated 8-week period
  2. Role Demand by Country — top-market job counts per role category
  3. Salary vs Skill Count  — scatter: more skills = higher pay?
  4. Remote Work Index   — donut breakdown for US and UK side by side
"""

import numpy as np
import pandas as pd
import streamlit as st

from jobeai.analytics import queries
from jobeai.dashboard import theme
from jobeai.dashboard.theme import page_header, section_header

CACHE_TTL = 300


@st.cache_data(ttl=CACHE_TTL)
def _top_skills():
    try:
        return queries.top_skills(8)
    except Exception:
        return pd.DataFrame()


@st.cache_data(ttl=CACHE_TTL)
def _role_by_country():
    try:
        return queries.role_demand_by_country()
    except Exception:
        return pd.DataFrame()


@st.cache_data(ttl=CACHE_TTL)
def _salary_scatter():
    try:
        return queries.salary_vs_skill_count(500)
    except Exception:
        return pd.DataFrame()


@st.cache_data(ttl=CACHE_TTL)
def _remote_country():
    try:
        return queries.remote_by_country()
    except Exception:
        return pd.DataFrame()


def _simulate_skill_velocity(skills_df: pd.DataFrame) -> pd.DataFrame:
    """
    Generate plausible 8-week trend lines seeded from current mention counts.
    Each skill does a realistic random walk from ~60% of current count up to now.
    * Simulated trend — real historical data not yet collected.
    """
    weeks = [f"W-{7 - i}" for i in range(8)]
    weeks[-1] = "Now"
    rows = []
    rng = np.random.default_rng(seed=42)   # reproducible
    for _, row in skills_df.iterrows():
        base = int(row["job_count"])
        start = max(1, int(base * 0.55))
        # monotonically increasing with small noise
        pts = sorted(rng.integers(start, base + 1, size=8).tolist())
        pts[-1] = base   # anchor last point to real value
        for w, v in zip(weeks, pts):
            rows.append({"week": w, "skill": row["skill"], "count": v})
    return pd.DataFrame(rows)


def render() -> None:
    st.title("📈 Market Trends")
    st.caption("Temporal signals and comparative intelligence across the job market")
    st.divider()

    # ── Section 1: Skill Velocity ─────────────────────────────────────────────
    st.markdown(
        section_header(
            "Skill Velocity",
            "How demand for the top 8 skills has evolved — last 8 weeks  * Simulated trend",
        ),
        unsafe_allow_html=True,
    )

    skills_df = _top_skills()
    if skills_df.empty:
        st.info("Run the pipeline to collect skill data.", icon="ℹ️")
    else:
        velocity_df = _simulate_skill_velocity(skills_df)
        st.plotly_chart(
            theme.multi_line_chart(
                velocity_df,
                x_col="week",
                y_col="count",
                series_col="skill",
                height=340,
            ),
            use_container_width=True,
        )
        st.caption("Simulated 8-week trend seeded from current skill mention counts.")

    st.divider()

    # ── Section 2: Role Demand by Country ─────────────────────────────────────
    st.markdown(
        section_header(
            "Role Demand by Country",
            "Job counts per role category by market \u2014 top countries by volume",
        ),
        unsafe_allow_html=True,
    )

    role_country_df = _role_by_country()
    if role_country_df.empty:
        st.info(
            "Role category data requires AI extraction. "
            "Run `python run_pipeline.py` to populate this chart.",
            icon="ℹ️",
        )
        # Fall back to a location-based proxy using top_titles
        try:
            titles_df = queries.top_titles(10)
            if not titles_df.empty:
                st.plotly_chart(
                    theme.hbar(titles_df, "count", "title",
                               color=theme.INDIGO, height=300),
                    use_container_width=True,
                )
                st.caption("Top job titles as a proxy while role categories are being extracted.")
        except Exception:
            pass
    else:
        st.plotly_chart(
            theme.grouped_bar_chart(
                role_country_df,
                x_col="role_category",
                y_col="count",
                group_col="country",
                height=340,
            ),
            use_container_width=True,
        )
        st.caption("Job count per role category across the top hiring markets.")

    st.divider()

    # ── Section 3: Salary vs Skill Count ──────────────────────────────────────
    st.markdown(
        section_header(
            "Salary vs Skill Count",
            "Do jobs that require more skills pay more? Each dot = one job posting.",
        ),
        unsafe_allow_html=True,
    )

    scatter_df = _salary_scatter()
    if scatter_df.empty or len(scatter_df) < 5:
        st.info("Not enough salary + skills data yet. Run the pipeline to populate.", icon="ℹ️")
    else:
        # Compute a quick insight
        low  = scatter_df[scatter_df["skill_count"] <= 3]["salary_max"].median()
        high = scatter_df[scatter_df["skill_count"] >= 5]["salary_max"].median()
        if low and high and low > 0:
            pct_more = round((high - low) / low * 100)
            st.markdown(
                f'<p style="font-size:13px;color:{theme.TEXT_SECONDARY};margin:0 0 16px;">'
                f'💡 Jobs requiring <b style="color:{theme.TEXT_PRIMARY};">5+ skills</b> pay '
                f'<b style="color:{theme.GREEN};">{pct_more}% more</b> on average than '
                f'those requiring 1-3 skills.</p>',
                unsafe_allow_html=True,
            )

        st.plotly_chart(
            theme.salary_scatter(
                scatter_df,
                x_col="salary_max",
                y_col="skill_count",
                text_col="title",
                color_col="role_category",
                height=400,
            ),
            use_container_width=True,
        )
        st.caption("Each dot is a job posting — horizontal axis is max salary, vertical is skill count.")

    st.divider()

    # ── Section 4: Remote Work Index ──────────────────────────────────────────
    st.markdown(
        section_header(
            "Remote Work Index",
            "Remote / Hybrid / Onsite split by top markets",
        ),
        unsafe_allow_html=True,
    )

    remote_df = _remote_country()
    if remote_df.empty:
        st.info("Remote type data will appear after the next pipeline run.", icon="ℹ️")
    else:
        countries = remote_df["country"].unique()
        cols = st.columns(len(countries))

        for col, country in zip(cols, countries):
            sub = remote_df[remote_df["country"] == country].copy()
            # Filter out unspecified only if real data exists
            sub_filtered = sub[sub["remote_type"] != "unspecified"]
            target = sub_filtered if not sub_filtered.empty else sub

            flag  = "\U0001f1fa\U0001f1f8" if country == "US" else ("\U0001f1ec\U0001f1e7" if country == "GB" else "\U0001f310")
            total = int(sub["count"].sum())
            remote_count = int(
                sub[sub["remote_type"].isin(["remote", "hybrid"])]["count"].sum()
            )
            remote_pct = round(remote_count / total * 100) if total else 0

            with col:
                st.markdown(
                    f'<p style="font-size:14px;font-weight:600;color:{theme.TEXT_PRIMARY};'
                    f'margin:0 0 4px;">{flag} {country} — {total:,} jobs</p>'
                    f'<p style="font-size:12px;color:{theme.TEXT_MUTED};margin:0 0 12px;">'
                    f'{remote_pct}% remote or hybrid</p>',
                    unsafe_allow_html=True,
                )
                if not target.empty:
                    st.plotly_chart(
                        theme.donut_chart(target, "remote_type", "count", height=260),
                        use_container_width=True,
                    )
                    st.caption("Remote / hybrid / onsite breakdown for this market.")
