"""
Market Trends page — real temporal and comparative intelligence.

Sections:
  0. Market Pulse          — 14-day hiring snapshot vs prior period (real DB data)
  1. Hiring by Week        — weekly job + company count time series
  2. Skill Velocity        — fastest-growing vs declining skills (30-day real delta)
  3. Role Demand by Country — top-market job counts per role category
  4. Salary vs Skill Count  — scatter: more skills = higher pay?
  5. Remote Work Index     — donut breakdown for US and UK side by side
"""

import logging

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

logger = logging.getLogger(__name__)

from jobeai.analytics import queries
from jobeai.dashboard import theme
from jobeai.dashboard.theme import (
    AMBER, BORDER, CARD, GREEN, INDIGO, PALETTE, ROSE,
    TEXT_MUTED, TEXT_PRIMARY, TEXT_SECONDARY,
    page_header, section_header,
)

CACHE_TTL = 300


# ── Data loaders ──────────────────────────────────────────────────────────────

@st.cache_data(ttl=CACHE_TTL)
def _market_pulse():
    try:
        return queries.market_change_summary(days=14)
    except Exception:
        return {}


@st.cache_data(ttl=CACHE_TTL)
def _hiring_by_week():
    try:
        return queries.hiring_by_week(weeks=12)
    except Exception:
        return pd.DataFrame()


@st.cache_data(ttl=CACHE_TTL)
def _skill_velocity():
    try:
        return queries.skill_velocity(days=30, limit=20)
    except Exception:
        return pd.DataFrame()


@st.cache_data(ttl=CACHE_TTL)
def _role_trend():
    try:
        return queries.role_trend_by_week(weeks=8)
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


def render() -> None:
    page_header("Market Trends", "Real-time signals from the tech job market")

    # ── Section 0: Market Pulse ───────────────────────────────────────────────
    st.markdown(
        section_header("Market Pulse", "14-day hiring snapshot vs prior period"),
        unsafe_allow_html=True,
    )

    pulse = _market_pulse()
    if pulse:
        new_j   = int(pulse.get("new_jobs",       0) or 0)
        prior_j = int(pulse.get("new_jobs_prior", 0) or 0)
        delta   = int(pulse.get("jobs_delta_pct", 0) or 0)
        n_cos   = int(pulse.get("new_companies",  0) or 0)
        rem_pct = float(pulse.get("remote_pct_recent", 0) or 0)
        rem_d   = float(pulse.get("remote_delta_pct",  0) or 0)
        top_sk  = str(pulse.get("top_new_skill") or "—")
        top_role = str(pulse.get("top_new_role") or "—").replace("_", " ").title()

        c1, c2, c3, c4 = st.columns(4)
        with c1:
            st.metric("New jobs (14 days)", f"{new_j:,}",
                      delta=f"{'+' if delta >= 0 else ''}{delta}% vs prior",
                      delta_color="normal")
        with c2:
            st.metric("Companies hiring", f"{n_cos:,}")
        with c3:
            st.metric("Remote share", f"{rem_pct:.0f}%",
                      delta=f"{'+' if rem_d >= 0 else ''}{rem_d:.1f}pp",
                      delta_color="normal")
        with c4:
            st.metric("Top new skill", top_sk)

        if top_role and top_role not in ("—", "None"):
            st.caption(f"Fastest-growing role category: **{top_role}**")
    else:
        st.info("Market pulse data will appear after the pipeline collects jobs with timestamps.", icon="ℹ️")

    st.divider()

    # ── Section 0b: What Changed This Week ───────────────────────────────────
    st.markdown(
        section_header("What Changed This Week", "Biggest skill demand movers in the past 7 days"),
        unsafe_allow_html=True,
    )

    vel_week = _skill_velocity()
    if not vel_week.empty and "velocity_pct" in vel_week.columns:
        rising  = vel_week[vel_week["velocity_pct"] > 0].head(3)
        falling = vel_week[vel_week["velocity_pct"] < 0].tail(3)

        c_up, c_down = st.columns(2, gap="large")

        with c_up:
            st.markdown(
                f'<p style="font-size:12px;font-weight:700;color:{GREEN};'
                f'text-transform:uppercase;letter-spacing:0.07em;margin:0 0 10px;">'
                f'📈 Rising demand</p>',
                unsafe_allow_html=True,
            )
            if not rising.empty:
                for _, r in rising.iterrows():
                    sk  = str(r["skill"])
                    pct = int(r["velocity_pct"])
                    st.markdown(
                        f'<div style="display:flex;justify-content:space-between;'
                        f'align-items:center;padding:8px 0;'
                        f'border-bottom:1px solid #21262d;">'
                        f'<span style="font-size:13px;font-weight:600;color:#e6edf3;">{sk}</span>'
                        f'<span style="font-size:12px;font-weight:700;color:{GREEN};'
                        f'background:rgba(16,185,129,0.1);border-radius:20px;'
                        f'padding:1px 9px;">+{pct}%</span>'
                        f'</div>',
                        unsafe_allow_html=True,
                    )
            else:
                st.caption("No rising skills this period.")

        with c_down:
            st.markdown(
                f'<p style="font-size:12px;font-weight:700;color:{ROSE};'
                f'text-transform:uppercase;letter-spacing:0.07em;margin:0 0 10px;">'
                f'📉 Cooling demand</p>',
                unsafe_allow_html=True,
            )
            if not falling.empty:
                for _, r in falling.iterrows():
                    sk  = str(r["skill"])
                    pct = int(r["velocity_pct"])
                    st.markdown(
                        f'<div style="display:flex;justify-content:space-between;'
                        f'align-items:center;padding:8px 0;'
                        f'border-bottom:1px solid #21262d;">'
                        f'<span style="font-size:13px;font-weight:600;color:#e6edf3;">{sk}</span>'
                        f'<span style="font-size:12px;font-weight:700;color:{ROSE};'
                        f'background:rgba(244,63,94,0.1);border-radius:20px;'
                        f'padding:1px 9px;">{pct}%</span>'
                        f'</div>',
                        unsafe_allow_html=True,
                    )
            else:
                st.caption("No falling skills this period.")
    else:
        st.info("Week-over-week change data requires jobs across multiple time periods.", icon="ℹ️")

    st.divider()

    # ── Section 1: Hiring by Week ─────────────────────────────────────────────
    st.markdown(
        section_header("Hiring by Week", "Weekly new job postings + companies actively hiring"),
        unsafe_allow_html=True,
    )

    weekly_df = _hiring_by_week()
    if not weekly_df.empty and len(weekly_df) >= 2:
        fig = go.Figure()
        fig.add_trace(go.Bar(
            x=weekly_df["week_start"].astype(str),
            y=weekly_df["jobs_posted"],
            name="Jobs posted",
            marker=dict(color=INDIGO, opacity=0.85),
            hovertemplate="<b>%{x}</b><br>Jobs posted: <b>%{y:,}</b><extra></extra>",
        ))
        fig.add_trace(go.Scatter(
            x=weekly_df["week_start"].astype(str),
            y=weekly_df["companies_hiring"],
            name="Companies hiring",
            mode="lines+markers",
            line=dict(color=GREEN, width=2),
            marker=dict(size=6),
            yaxis="y2",
            hovertemplate="<b>%{x}</b><br>Companies: <b>%{y:,}</b><extra></extra>",
        ))
        fig.update_layout(
            yaxis2=dict(
                title="Companies",
                overlaying="y", side="right",
                gridcolor="rgba(0,0,0,0)",
                tickfont=dict(color=TEXT_MUTED, size=11),
            ),
            barmode="overlay",
        )
        fig = theme.chart(
            fig,
            title="Hiring by week",
            subtitle="Jobs posted (bars) vs unique companies hiring (line)",
            height=320,
            source="JobeAI database",
        )
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("Hiring timeline appears after jobs accumulate across multiple weeks.", icon="ℹ️")

    st.divider()

    # ── Section 2: Skill Velocity ─────────────────────────────────────────────
    st.markdown(
        section_header(
            "Skill Velocity",
            "Fastest-growing vs declining skills — 30-day demand change",
        ),
        unsafe_allow_html=True,
    )

    vel_df = _skill_velocity()
    if not vel_df.empty and "velocity_pct" in vel_df.columns:
        rising  = vel_df[vel_df["velocity_pct"] > 0].head(8)
        falling = vel_df[vel_df["velocity_pct"] < 0].tail(5)

        if not rising.empty:
            top_skill = str(rising.iloc[0]["skill"])
            top_vel   = int(rising.iloc[0]["velocity_pct"])
            st.markdown(
                f'<p style="font-size:13px;color:{TEXT_SECONDARY};margin:0 0 12px;">'
                f'💡 <b style="color:{TEXT_PRIMARY};">{top_skill}</b> demand is up '
                f'<b style="color:{GREEN};">+{top_vel}%</b> in the last 30 days.</p>',
                unsafe_allow_html=True,
            )

        # Diverging bar chart — growing right, declining left
        fig = go.Figure()

        if not rising.empty:
            fig.add_trace(go.Bar(
                name="Growing",
                y=rising["skill"].tolist(),
                x=rising["velocity_pct"].tolist(),
                orientation="h",
                marker=dict(color=GREEN, opacity=0.85),
                hovertemplate="<b>%{y}</b><br>+%{x:.0f}% growth<extra></extra>",
            ))
        if not falling.empty:
            fig.add_trace(go.Bar(
                name="Declining",
                y=falling["skill"].tolist(),
                x=falling["velocity_pct"].tolist(),
                orientation="h",
                marker=dict(color=ROSE, opacity=0.85),
                hovertemplate="<b>%{y}</b><br>%{x:.0f}% change<extra></extra>",
            ))

        fig.add_vline(x=0, line_color="#30363d", line_width=2)
        fig.update_xaxes(ticksuffix="%", zeroline=True, zerolinecolor="#374151", zerolinewidth=2)
        fig = theme.chart(
            fig,
            title="Skill velocity",
            subtitle="30-day demand change · Green = growing · Red = declining",
            height=420,
            source="JobeAI trend analysis",
        )
        st.plotly_chart(fig, use_container_width=True)

        # 2026 global context box
        st.markdown(
            '<div style="background:rgba(99,102,241,0.05);border:1px solid rgba(99,102,241,0.18);'
            'border-left:3px solid #6366f1;border-radius:8px;padding:14px 18px;margin:16px 0 0;">'
            '<div style="font-size:11px;font-weight:700;color:#6366f1;letter-spacing:0.06em;'
            'text-transform:uppercase;margin-bottom:8px;">🌍 2026 Global Context</div>'
            '<div style="font-size:13px;color:#8b949e;line-height:1.85;">'
            '• AI specialist roles grew <b style="color:#e6edf3;">176%</b> in India and '
            '<b style="color:#e6edf3;">151%</b> in the UK year-over-year<br>'
            '• Jobs mentioning AI skills pay <b style="color:#e6edf3;">28% more</b> on average '
            '(IEEE 2026)<br>'
            '• <b style="color:#e6edf3;">39%</b> of current technical skills will be obsolete '
            'by 2030 (WEF)<br>'
            '• DevOps salary growth: <b style="color:#e6edf3;">+2.3% YoY</b> — highest among '
            'engineering roles (Robert Half 2026)'
            '</div></div>',
            unsafe_allow_html=True,
        )
    else:
        st.info("Skill velocity data requires jobs collected across multiple time periods.", icon="ℹ️")

    st.divider()

    # ── Section 3: Role Demand by Country ─────────────────────────────────────
    st.markdown(
        section_header(
            "Role Demand by Country",
            "Job counts per role category by market — top countries by volume",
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
        try:
            titles_df = queries.top_titles(10)
            if not titles_df.empty:
                st.plotly_chart(
                    theme.hbar(titles_df, "count", "title",
                               color=theme.INDIGO, height=300),
                    use_container_width=True,
                )
                st.caption("Top job titles as a proxy while role categories are being extracted.")
        except Exception as exc:
            logger.warning("Could not render fallback title chart: %s", exc)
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

    # ── Section 4: Salary vs Skill Count ──────────────────────────────────────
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
        low  = scatter_df[scatter_df["skill_count"] <= 3]["salary_max"].median()
        high = scatter_df[scatter_df["skill_count"] >= 5]["salary_max"].median()
        if low and high and low > 0:
            pct_more = round((high - low) / low * 100)
            st.markdown(
                f'<p style="font-size:13px;color:{TEXT_SECONDARY};margin:0 0 16px;">'
                f'💡 Jobs requiring <b style="color:{TEXT_PRIMARY};">5+ skills</b> pay '
                f'<b style="color:{GREEN};">{pct_more}% more</b> on average than '
                f'those requiring 1–3 skills.</p>',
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

    # ── Section 5: Remote Work Index ──────────────────────────────────────────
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
            sub_filtered = sub[sub["remote_type"] != "unspecified"]
            target = sub_filtered if not sub_filtered.empty else sub
            flag  = "\U0001f1fa\U0001f1f8" if country == "US" else (
                    "\U0001f1ec\U0001f1e7" if country == "GB" else "\U0001f310")
            total = int(sub["count"].sum())
            remote_count = int(sub[sub["remote_type"].isin(["remote", "hybrid"])]["count"].sum())
            remote_pct = round(remote_count / total * 100) if total else 0
            with col:
                st.markdown(
                    f'<p style="font-size:14px;font-weight:600;color:{TEXT_PRIMARY};'
                    f'margin:0 0 4px;">{flag} {country} — {total:,} jobs</p>'
                    f'<p style="font-size:12px;color:{TEXT_MUTED};margin:0 0 12px;">'
                    f'{remote_pct}% remote or hybrid</p>',
                    unsafe_allow_html=True,
                )
                if not target.empty:
                    st.plotly_chart(
                        theme.donut_chart(target, "remote_type", "count", height=260),
                        use_container_width=True,
                    )
                    st.caption("Remote / hybrid / onsite breakdown for this market.")
