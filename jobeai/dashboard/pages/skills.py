"""
Skills & AI page.

Layout:
  1. Page header
  2. KPI strip (unique skills, most in-demand, top category)
  3. Tabs:
       Top Skills   — horizontal bar
       By Category  — donut + bar side-by-side
       Skill × Pay  — bubble scatter + ranked bar
  4. Full skills table (expandable)
"""

import streamlit as st

from jobeai.analytics import queries
from jobeai.dashboard import theme
from jobeai.dashboard.theme import page_header

CACHE_TTL = 300


@st.cache_data(ttl=CACHE_TTL)
def _top_skills():   return queries.top_skills(25)

@st.cache_data(ttl=CACHE_TTL)
def _by_category():  return queries.skills_by_category()

@st.cache_data(ttl=CACHE_TTL)
def _vs_salary():    return queries.skills_vs_salary(20)


def render():
    page_header("What's Being Hired", "Most demanded skills extracted from job descriptions · ranked by market mentions", "🔧")

    with st.spinner("Loading skills data…"):
        try:
            skills_df   = _top_skills()
            category_df = _by_category()
            salary_df   = _vs_salary()
        except Exception:
            st.error("Could not load skills data. Is PostgreSQL running?")
            return

    if skills_df.empty:
        st.markdown(
            f"""
            <div style="background:{theme.CARD};border:1px solid {theme.BORDER};
                        border-left:3px solid {theme.AMBER};border-radius:12px;
                        padding:24px 28px;max-width:580px;">
                <p style="font-size:16px;font-weight:600;color:{theme.TEXT_PRIMARY};
                           margin:0 0 8px;">Skills extraction not yet run</p>
                <p style="font-size:14px;color:{theme.TEXT_SECONDARY};margin:0;line-height:1.6;">
                    Skills are extracted from job descriptions during ingestion.<br>
                    Run <code style="background:rgba(255,255,255,0.08);padding:2px 6px;
                    border-radius:4px;font-size:13px;">make pipeline</code> to populate this page.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        return

    # ── KPI strip ─────────────────────────────────────────────────────────────
    top_skill    = skills_df["skill"].iloc[0]
    top_count    = int(skills_df["job_count"].iloc[0])
    unique_count = len(skills_df)
    top_cat      = category_df["category"].iloc[0].title() if not category_df.empty else "—"

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Skills Tracked",   str(unique_count))
    c2.metric("Most In-Demand",   top_skill)
    c3.metric(f"{top_skill} Postings", f"{top_count:,}")
    c4.metric("Top Category",     top_cat)

    st.divider()

    # ── Tabs ──────────────────────────────────────────────────────────────────
    tab1, tab2, tab3 = st.tabs([
        "📊  Top Skills",
        "🗂  By Category",
        "💰  Skill × Salary",
    ])

    with tab1:
        st.markdown(
            theme.section_header("Skill Demand Ranking", "Sorted by number of job postings"),
            unsafe_allow_html=True,
        )
        st.plotly_chart(
            theme.hbar(
                skills_df, "job_count", "skill",
                color=theme.INDIGO,
                height=max(380, len(skills_df) * 26),
            ),
            use_container_width=True,
        )
        st.caption("Skills ranked by number of job postings that mention them.")

    with tab2:
        col_left, col_right = st.columns([1, 1])
        with col_left:
            st.markdown(
                theme.section_header("Share by Category"),
                unsafe_allow_html=True,
            )
            if not category_df.empty:
                st.plotly_chart(
                    theme.donut_chart(category_df, "category", "job_count", height=300),
                    use_container_width=True,
                )
                st.caption("Share of job postings mentioning each skill category.")
            else:
                st.info("No category data available yet.", icon="ℹ️")
        with col_right:
            st.markdown(
                theme.section_header("Category Volume"),
                unsafe_allow_html=True,
            )
            if not category_df.empty:
                st.plotly_chart(
                    theme.hbar(category_df, "job_count", "category",
                               color=theme.CYAN, height=300),
                    use_container_width=True,
                )
                st.caption("Total postings per skill category.")
            else:
                st.info("No category data available yet.", icon="ℹ️")

    with tab3:
        if salary_df.empty:
            st.info(
                "Need at least 3 postings per skill that include salary data. "
                "More data will unlock this view.",
                icon="ℹ️",
            )
        else:
            st.markdown(
                theme.section_header(
                    "Demand vs Salary",
                    "Bubble size = number of postings. X-axis = average salary.",
                ),
                unsafe_allow_html=True,
            )
            col_left, col_right = st.columns([3, 2])
            with col_left:
                st.plotly_chart(
                    theme.scatter_chart(
                        salary_df,
                        x_col="avg_salary",
                        y_col="job_count",
                        text_col="skill",
                        color_col="category" if "category" in salary_df.columns else None,
                        height=400,
                    ),
                    use_container_width=True,
                )
                st.caption("Each bubble is a skill — size shows posting count, x-axis shows average salary.")
            with col_right:
                st.markdown(
                    theme.section_header("Highest-Paying Skills"),
                    unsafe_allow_html=True,
                )
                st.plotly_chart(
                    theme.hbar(
                        salary_df.sort_values("avg_salary", ascending=False),
                        "avg_salary", "skill",
                        color=theme.GREEN,
                        height=max(350, len(salary_df) * 26),
                    ),
                    use_container_width=True,
                )
                st.caption("Skills ranked by average salary in postings that include them.")

    st.divider()

    # ── Full skills table ─────────────────────────────────────────────────────
    with st.expander("📋  Full Skills Table"):
        display = skills_df.copy()
        display.columns = ["Skill", "Category", "# Jobs"]
        st.dataframe(display, use_container_width=True, hide_index=True)
