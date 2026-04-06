"""
Company Deep Dive — per-company intelligence page.

URL routing: ?company=stripe  (via st.query_params)
Clickable from Browse Jobs, Company Intel, and Overview feeds.
"""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from markupsafe import escape

from jobeai.analytics import queries
from jobeai.dashboard.theme import (
    AMBER, BORDER, CARD, CYAN, GREEN, INDIGO, INDIGO_SOFT, PALETTE,
    PURPLE, ROSE, SENIORITY_COLORS, TEXT_MUTED, TEXT_PRIMARY, TEXT_SECONDARY,
)

CACHE_TTL = 300


# ── Cached query wrappers ────────────────────────────────────────────────────────

@st.cache_data(ttl=CACHE_TTL)
def _company_jobs(company_name: str) -> pd.DataFrame:
    return queries.company_jobs(company_name)


@st.cache_data(ttl=CACHE_TTL)
def _company_skills(company_name: str, limit: int = 10) -> pd.DataFrame:
    return queries.company_skills(company_name, limit=limit)


@st.cache_data(ttl=CACHE_TTL)
def _search_companies(query: str, limit: int = 10) -> list[str]:
    return queries.search_companies(query, limit=limit)


@st.cache_data(ttl=CACHE_TTL)
def _top_companies_list(limit: int = 100) -> list[str]:
    return queries.top_companies_list(limit=limit)


# ── Helpers ─────────────────────────────────────────────────────────────────────

def _salary_str(lo, hi) -> str:
    try:
        has_lo = lo and not pd.isna(lo) and float(lo) > 0
        has_hi = hi and not pd.isna(hi) and float(hi) > 0
        if has_lo and has_hi:
            return f"${int(float(lo)):,} – ${int(float(hi)):,}"
        if has_hi:
            return f"Up to ${int(float(hi)):,}"
        if has_lo:
            return f"From ${int(float(lo)):,}"
    except Exception:
        pass
    return "Salary not disclosed"


def _circle(name: str, size: int = 48, font: int = 20) -> str:
    initial = name[0].upper() if name else "?"
    color   = PALETTE[abs(hash(name)) % len(PALETTE)]
    return (
        f'<div style="width:{size}px;height:{size}px;border-radius:12px;flex-shrink:0;'
        f"background:{color}22;border:1px solid {color}44;"
        f"display:flex;align-items:center;justify-content:center;"
        f'font-size:{font}px;font-weight:800;color:{color};">{initial}</div>'
    )


# ── Page ────────────────────────────────────────────────────────────────────────

def render() -> None:
    try:
        _render_inner()
    except Exception as exc:
        st.error("Company profile failed to load. Please refresh.")
        with st.expander("Details"):
            st.code(str(exc))
        if st.button("🔄 Retry"):
            st.cache_data.clear()
            st.rerun()


def _render_inner() -> None:
    # ── Resolve company from query params or selector ──────────────────────────
    params = st.query_params
    company_name = params.get("company", "").strip()

    # Company selector (always shown)
    all_companies = _top_companies_list()

    if not company_name or company_name not in all_companies:
        st.markdown(
            f'<h1 style="color:{TEXT_PRIMARY};font-size:26px;font-weight:700;'
            f'letter-spacing:-0.02em;margin:0 0 4px;">🏢 Company Profile</h1>'
            f'<p style="color:{TEXT_MUTED};font-size:14px;margin:0 0 24px;">'
            f'Deep-dive intelligence for any company in our database</p>',
            unsafe_allow_html=True,
        )

        selected = st.selectbox(
            "Select a company",
            ["— choose one —"] + all_companies,
            key="cp_selector",
        )
        if selected and selected != "— choose one —":
            st.query_params["company"] = selected
            st.rerun()
        return

    # ── Load company data ──────────────────────────────────────────────────────
    with st.spinner(f"Loading {company_name}…"):
        jobs_df  = _company_jobs(company_name)
        skill_df = _company_skills(company_name)

    if jobs_df.empty:
        st.warning(f"No jobs found for **{escape(company_name)}**.")
        if st.button("← Back to company list"):
            st.query_params.clear()
            st.rerun()
        return

    # ── Metrics ────────────────────────────────────────────────────────────────
    total_jobs  = len(jobs_df)
    remote_ct   = int((jobs_df["remote_type"] == "remote").sum())
    remote_pct  = round(remote_ct / total_jobs * 100) if total_jobs else 0
    sal_vals    = jobs_df[jobs_df["salary_max"] > 0]["salary_max"].dropna() if "salary_max" in jobs_df.columns else pd.Series()
    avg_sal     = int(sal_vals.mean()) if len(sal_vals) > 0 else None
    top_role    = jobs_df["role_category"].mode()[0] if "role_category" in jobs_df.columns and not jobs_df["role_category"].dropna().empty else "varied"

    color = PALETTE[abs(hash(company_name)) % len(PALETTE)]
    initial = company_name[0].upper()

    # ── HEADER ─────────────────────────────────────────────────────────────────
    back_col, _ = st.columns([1, 8])
    with back_col:
        if st.button("← All companies"):
            st.query_params.clear()
            st.rerun()

    st.markdown(
        f'<div style="background:{CARD};border:1px solid {BORDER};'
        f'border-radius:12px;padding:24px;margin:8px 0 20px;">'
        f'<div style="display:flex;align-items:center;gap:18px;">'
        f'{_circle(company_name, 56, 22)}'
        f'<div>'
        f'<h2 style="font-size:22px;font-weight:800;color:{TEXT_PRIMARY};margin:0 0 4px;">'
        f'{escape(company_name)}</h2>'
        f'<p style="font-size:13px;color:{TEXT_MUTED};margin:0;">'
        f'{total_jobs:,} open roles'
        f'{" · Avg " + "$" + f"{avg_sal:,}" if avg_sal else ""}'
        f'{" · Remote-friendly" if remote_pct >= 50 else ""}'
        f'</p></div></div></div>',
        unsafe_allow_html=True,
    )

    # ── SECTION 1: Snapshot metrics ────────────────────────────────────────────
    m1, m2, m3, m4 = st.columns(4)
    with m1:
        st.metric("Open roles", f"{total_jobs:,}")
    with m2:
        st.metric("Most common type", top_role.replace("_", " ").title() if top_role else "—")
    with m3:
        sal_range = ""
        if len(sal_vals) > 0:
            sal_range = f"${int(sal_vals.min()):,} – ${int(sal_vals.max()):,}"
        st.metric("Salary range", sal_range or "Not disclosed")
    with m4:
        st.metric("Remote-friendly", f"{remote_pct}%")

    st.divider()

    # ── SECTION 2: What they look for ──────────────────────────────────────────
    st.markdown(
        f'<p style="font-size:13px;font-weight:700;letter-spacing:0.08em;'
        f'text-transform:uppercase;color:{TEXT_MUTED};margin:0 0 8px;">'
        f'What {escape(company_name)} looks for</p>',
        unsafe_allow_html=True,
    )

    if skill_df.empty:
        st.info("No skill data extracted yet for this company.")
    else:
        top_skill = skill_df.iloc[0]["name"] if not skill_df.empty else ""
        top_pct   = int(skill_df.iloc[0]["pct"]) if not skill_df.empty else 0
        st.caption(
            f'{escape(company_name)} mentions **{escape(top_skill)}** in '
            f'{top_pct}% of their job postings'
        )

        for i, (_, row) in enumerate(skill_df.iterrows()):
            pct   = int(row.get("pct") or 0)
            c_bar = PALETTE[i % len(PALETTE)]
            st.markdown(
                f'<div style="display:flex;align-items:center;gap:12px;'
                f'padding:6px 0;border-bottom:1px solid {BORDER};">'
                f'<span style="font-size:13px;font-weight:600;color:{TEXT_PRIMARY};'
                f'min-width:160px;">{escape(str(row["name"]))}</span>'
                f'<div style="flex:1;height:6px;background:{BORDER};border-radius:3px;">'
                f'<div style="height:6px;width:{pct}%;background:{c_bar};'
                f'border-radius:3px;opacity:0.8;"></div></div>'
                f'<span style="font-size:12px;color:{TEXT_MUTED};'
                f'min-width:36px;text-align:right;">{pct}%</span></div>',
                unsafe_allow_html=True,
            )

    st.divider()

    # ── SECTION 3: Open roles ──────────────────────────────────────────────────
    st.markdown(
        f'<p style="font-size:13px;font-weight:700;letter-spacing:0.08em;'
        f'text-transform:uppercase;color:{TEXT_MUTED};margin:0 0 8px;">'
        f'Open roles right now</p>',
        unsafe_allow_html=True,
    )

    for _, job in jobs_df.iterrows():
        with st.container(border=True):
            c1, c2 = st.columns([4, 1])
            with c1:
                title = str(job.get("title", ""))
                loc   = str(job.get("location", "")) or "Location n/a"
                sen   = str(job.get("seniority", "")) or ""
                rem   = str(job.get("remote_type", "")) or ""
                sal   = _salary_str(job.get("salary_min"), job.get("salary_max"))
                sen_color = SENIORITY_COLORS.get(sen.lower(), TEXT_MUTED) if sen else TEXT_MUTED

                badges = ""
                if sen and sen not in ("nan", "None", ""):
                    badges += (
                        f'<span style="font-size:11px;font-weight:600;color:{sen_color};'
                        f'background:rgba(0,0,0,.3);border:1px solid {sen_color}30;'
                        f'border-radius:20px;padding:2px 8px;margin-left:6px;">'
                        f'{sen.title()}</span>'
                    )

                st.markdown(
                    f'<p style="font-size:15px;font-weight:700;color:{TEXT_PRIMARY};margin:0 0 2px;">'
                    f'{escape(title)}{badges}</p>'
                    f'<p style="font-size:12px;color:{TEXT_SECONDARY};margin:0;">'
                    f'{escape(loc)}'
                    f'{" · " + rem.title() if rem and rem not in ("nan", "None", "") else ""}'
                    f' · <span style="color:{GREEN};font-weight:600;">{sal}</span></p>',
                    unsafe_allow_html=True,
                )
            with c2:
                url = str(job.get("source_url", ""))
                if url and url not in ("nan", "None", ""):
                    st.link_button("Apply →", url, use_container_width=True)

    st.divider()

    # ── SECTION 4: Seniority distribution ──────────────────────────────────────
    sen_counts = jobs_df["seniority"].dropna().value_counts()
    sen_counts = sen_counts[sen_counts.index.str.strip().ne("")]
    if not sen_counts.empty:
        st.markdown(
            f'<p style="font-size:13px;font-weight:700;letter-spacing:0.08em;'
            f'text-transform:uppercase;color:{TEXT_MUTED};margin:0 0 8px;">'
            f'Seniority distribution</p>',
            unsafe_allow_html=True,
        )

        labels = sen_counts.index.tolist()
        values = sen_counts.values.tolist()
        colors = [SENIORITY_COLORS.get(str(l).lower(), INDIGO) for l in labels]

        dom_sen = labels[0] if labels else "Senior"
        dom_pct = round(values[0] / sum(values) * 100) if sum(values) > 0 else 0
        st.caption(f"{escape(company_name)} is hiring mostly **{dom_sen.title()}+** engineers ({dom_pct}%)")

        fig = go.Figure(go.Pie(
            labels=[l.title() for l in labels],
            values=values,
            hole=0.62,
            marker=dict(colors=colors, line=dict(color="#0a0f1e", width=2)),
            textfont=dict(color=TEXT_PRIMARY, size=11),
            hovertemplate="<b>%{label}</b><br>%{value} jobs (%{percent})<extra></extra>",
        ))
        fig.update_layout(
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor=CARD,
            height=240,
            margin=dict(l=10, r=10, t=10, b=10),
            showlegend=True,
            legend=dict(
                font=dict(color=TEXT_SECONDARY, size=11),
                bgcolor="rgba(0,0,0,0)",
                x=1.02, y=0.5,
            ),
        )
        st.plotly_chart(fig, use_container_width=True)
        st.divider()

    # ── SECTION 5: How to get hired ────────────────────────────────────────────
    st.markdown(
        f'<p style="font-size:13px;font-weight:700;letter-spacing:0.08em;'
        f'text-transform:uppercase;color:{TEXT_MUTED};margin:0 0 8px;">'
        f'How to get hired at {escape(company_name)}</p>',
        unsafe_allow_html=True,
    )

    if not skill_df.empty:
        top5 = skill_df.head(5)["name"].tolist()
        top_pct_val = int(skill_df.iloc[0]["pct"]) if not skill_df.empty else 0
        skills_str = ", ".join(f"**{s}**" for s in top5)
        st.markdown(
            f'<div style="background:{INDIGO_SOFT};border:1px solid {INDIGO}30;'
            f'border-radius:10px;padding:16px 20px;">'
            f'<p style="font-size:14px;color:{TEXT_SECONDARY};margin:0;line-height:1.7;">'
            f'To get hired at <b style="color:{TEXT_PRIMARY};">{escape(company_name)}</b>, '
            f'focus on: '
            + ", ".join(
                f'<b style="color:{INDIGO};">{escape(s)}</b>'
                for s in top5
            )
            + f'. These appear in <b style="color:{TEXT_PRIMARY};">{top_pct_val}%+</b> '
            f'of their open roles. '
            f'{"Strong salary data suggests they pay competitively for experienced engineers." if avg_sal and avg_sal > 100000 else "Check individual listings for salary details."}'
            f'</p></div>',
            unsafe_allow_html=True,
        )
    else:
        st.info("Apply directly — visit their job listings above for specific requirements.")


def navigate_to_company(company_name: str) -> None:
    """Call from other pages to navigate to a company profile."""
    st.query_params["company"] = company_name
