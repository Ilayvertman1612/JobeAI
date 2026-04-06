"""
AI Impact Radar — "Is AI replacing my job?"

Analyses 4,306 real job postings to surface how much each role category
mentions AI/ML, which skills survive alongside AI, and which paths are safest.
"""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from markupsafe import escape
from sqlalchemy import text

from jobeai.db.session import get_engine
from jobeai.dashboard.theme import (
    AMBER, AMBER_SOFT, BORDER, CARD, CYAN, CYAN_SOFT, GREEN, GREEN_SOFT,
    INDIGO, INDIGO_SOFT, PALETTE, PURPLE, ROSE, ROSE_SOFT,
    TEXT_MUTED, TEXT_PRIMARY, TEXT_SECONDARY,
)

CACHE_TTL = 300

_ROLE_LABELS = {
    "software_engineering": "Software Engineering",
    "data":                 "Data / ML",
    "devops":               "DevOps / Platform",
    "product":              "Product",
    "design":               "Design",
    "other":                "Other",
}


# ── Queries ─────────────────────────────────────────────────────────────────────

@st.cache_data(ttl=CACHE_TTL)
def _ai_exposure_by_category() -> pd.DataFrame:
    sql = text("""
        SELECT
            role_category,
            COUNT(*) AS total,
            SUM(CASE WHEN
                lower(description) LIKE '%artificial intelligence%'
                OR lower(description) LIKE '%machine learning%'
                OR lower(description) LIKE '% ai %'
                OR lower(description) LIKE '%chatgpt%'
                OR lower(description) LIKE '%copilot%'
                OR lower(description) LIKE '%llm%'
                OR lower(description) LIKE '%openai%'
                OR lower(description) LIKE '%generative ai%'
            THEN 1 ELSE 0 END) AS ai_mentions,
            ROUND(100.0 * SUM(CASE WHEN
                lower(description) LIKE '%artificial intelligence%'
                OR lower(description) LIKE '%machine learning%'
                OR lower(description) LIKE '% ai %'
                OR lower(description) LIKE '%chatgpt%'
                OR lower(description) LIKE '%copilot%'
                OR lower(description) LIKE '%llm%'
                OR lower(description) LIKE '%openai%'
                OR lower(description) LIKE '%generative ai%'
            THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0)) AS ai_pct,
            AVG(NULLIF(salary_max, 0)) AS avg_salary
        FROM jobs
        WHERE role_category IS NOT NULL
        GROUP BY role_category
        HAVING COUNT(*) >= 5
        ORDER BY ai_pct DESC
    """)
    with get_engine().connect() as conn:
        return pd.read_sql(sql, conn)


@st.cache_data(ttl=CACHE_TTL)
def _survival_skills(limit: int = 20) -> pd.DataFrame:
    """Top skills that appear in jobs which ALSO mention AI."""
    sql = text("""
        SELECT s.name, COUNT(js.job_id) AS cnt
        FROM skills s
        JOIN job_skills js ON js.skill_id = s.id
        JOIN jobs j ON j.id = js.job_id
        WHERE (
            lower(j.description) LIKE '%machine learning%'
            OR lower(j.description) LIKE '% ai %'
            OR lower(j.description) LIKE '%artificial intelligence%'
            OR lower(j.description) LIKE '%llm%'
            OR lower(j.description) LIKE '%openai%'
        )
        GROUP BY s.name
        ORDER BY cnt DESC
        LIMIT :lim
    """)
    with get_engine().connect() as conn:
        return pd.read_sql(sql, conn, params={"lim": limit})


@st.cache_data(ttl=CACHE_TTL)
def _safe_paths() -> list[dict]:
    """Role categories with low AI exposure + high salary."""
    sql = text("""
        SELECT
            role_category,
            COUNT(*) AS job_count,
            AVG(NULLIF(salary_max, 0)) AS avg_salary,
            ROUND(100.0 * SUM(CASE WHEN
                lower(description) LIKE '%machine learning%'
                OR lower(description) LIKE '% ai %'
                OR lower(description) LIKE '%artificial intelligence%'
            THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0)) AS ai_pct
        FROM jobs
        WHERE role_category IS NOT NULL
        GROUP BY role_category
        HAVING COUNT(*) >= 10
        ORDER BY ai_pct ASC, avg_salary DESC NULLS LAST
        LIMIT 3
    """)
    with get_engine().connect() as conn:
        df = pd.read_sql(sql, conn)
    return df.to_dict("records")


@st.cache_data(ttl=CACHE_TTL)
def _role_category_for_title(title: str) -> str | None:
    sql = text("""
        SELECT role_category, COUNT(*) AS cnt
        FROM jobs
        WHERE lower(title) LIKE :q AND role_category IS NOT NULL
        GROUP BY role_category
        ORDER BY cnt DESC
        LIMIT 1
    """)
    with get_engine().connect() as conn:
        row = conn.execute(sql, {"q": f"%{title.lower()}%"}).fetchone()
    return row[0] if row else None


@st.cache_data(ttl=CACHE_TTL)
def _pivot_skills_for_category(target_cat: str, limit: int = 6) -> list[str]:
    sql = text("""
        SELECT s.name
        FROM skills s
        JOIN job_skills js ON js.skill_id = s.id
        JOIN jobs j ON j.id = js.job_id
        WHERE j.role_category = :cat
        GROUP BY s.name
        ORDER BY COUNT(js.job_id) DESC
        LIMIT :lim
    """)
    with get_engine().connect() as conn:
        rows = conn.execute(sql, {"cat": target_cat, "lim": limit}).fetchall()
    return [r[0] for r in rows]


# ── Helpers ─────────────────────────────────────────────────────────────────────

_PIVOT_ADJACENT = {
    "software_engineering": ("DevOps / Platform", "devops"),
    "data":                 ("Software Engineering", "software_engineering"),
    "devops":               ("Data / ML", "data"),
    "product":              ("Software Engineering", "software_engineering"),
    "design":               ("Product", "product"),
    "other":                ("DevOps / Platform", "devops"),
}

_PATH_ICONS = {
    "software_engineering": "💻",
    "data":                 "📊",
    "devops":               "⚙️",
    "product":              "📋",
    "design":               "🎨",
    "other":                "🔧",
}


def _disruption_level(pct) -> tuple[str, str]:
    p = float(pct or 0)
    if p >= 60:
        return "🔴 High disruption",    ROSE
    if p >= 30:
        return "🟡 Medium disruption",  AMBER
    return "🟢 Lower disruption",       GREEN


# ── Page ────────────────────────────────────────────────────────────────────────

def render() -> None:
    try:
        _render_inner()
    except Exception as exc:
        st.error("Page failed to load. Please refresh.")
        with st.expander("Details"):
            st.code(str(exc))
        if st.button("🔄 Retry"):
            st.cache_data.clear()
            st.rerun()


def _render_inner() -> None:
    st.markdown(
        f'<h1 style="color:{TEXT_PRIMARY};font-size:26px;font-weight:700;'
        f'letter-spacing:-0.02em;margin:0 0 4px;">🤖 AI Impact Radar</h1>'
        f'<p style="color:{TEXT_MUTED};font-size:14px;margin:0 0 24px;">'
        f'Analysing which roles AI is disrupting — based on what jobs actually say</p>',
        unsafe_allow_html=True,
    )

    with st.spinner("Loading AI exposure data…"):
        exposure_df  = _ai_exposure_by_category()
        survival_df  = _survival_skills()
        safe_paths   = _safe_paths()

    if exposure_df.empty:
        st.warning("Not enough categorised jobs yet. Run the pipeline to ingest more data.")
        return

    # ── SECTION 1: AI Exposure bar chart ───────────────────────────────────────
    st.markdown(
        f'<p style="font-size:13px;font-weight:700;letter-spacing:0.08em;'
        f'text-transform:uppercase;color:{TEXT_MUTED};margin:0 0 12px;">'
        f'AI Exposure by Role Category</p>',
        unsafe_allow_html=True,
    )
    st.caption("% of job postings in each category that mention AI, machine learning, LLMs, or AI tools")

    # Build horizontal bar chart
    df = exposure_df.copy()
    df["label"] = df["role_category"].map(
        lambda x: _ROLE_LABELS.get(str(x), str(x))
    )
    df["ai_pct_num"] = pd.to_numeric(df["ai_pct"], errors="coerce").fillna(0)
    bar_colors = [_disruption_level(p)[1] for p in df["ai_pct_num"]]
    hover_text = [
        f"<b>{lbl}</b><br>AI mentions: {int(pct)}%<br>Total jobs: {int(tot):,}"
        for lbl, pct, tot in zip(df["label"], df["ai_pct_num"], df["total"])
    ]

    fig = go.Figure(go.Bar(
        x=df["ai_pct_num"],
        y=df["label"],
        orientation="h",
        marker_color=bar_colors,
        text=[f"{int(p)}%" for p in df["ai_pct_num"]],
        textposition="outside",
        textfont=dict(color=TEXT_PRIMARY, size=12),
        hovertext=hover_text,
        hoverinfo="text",
    ))
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor=CARD,
        height=max(260, len(df) * 50),
        margin=dict(l=10, r=60, t=10, b=10),
        xaxis=dict(
            range=[0, 110],
            ticksuffix="%",
            gridcolor=BORDER,
            tickfont=dict(color=TEXT_MUTED),
        ),
        yaxis=dict(
            autorange="reversed",
            tickfont=dict(color=TEXT_SECONDARY, size=13),
        ),
        font=dict(family="Inter, sans-serif"),
        hoverlabel=dict(bgcolor="#1a2336", bordercolor=BORDER, font_color=TEXT_PRIMARY),
    )
    st.plotly_chart(fig, use_container_width=True)

    # Disruption legend
    legend_cols = st.columns(3)
    for col, (label, color) in zip(legend_cols, [
        ("🔴 High disruption (>60%)",   ROSE),
        ("🟡 Medium disruption (30–60%)", AMBER),
        ("🟢 Lower disruption (<30%)",   GREEN),
    ]):
        with col:
            st.markdown(
                f'<p style="font-size:12px;color:{color};text-align:center;'
                f'background:{color}12;border:1px solid {color}30;'
                f'border-radius:8px;padding:6px;">{label}</p>',
                unsafe_allow_html=True,
            )

    st.divider()

    # ── SECTION 2: Skills that survive AI ──────────────────────────────────────
    st.markdown(
        f'<p style="font-size:13px;font-weight:700;letter-spacing:0.08em;'
        f'text-transform:uppercase;color:{TEXT_MUTED};margin:0 0 8px;">'
        f'The Skills That Survive AI</p>'
        f'<p style="font-size:13px;color:{TEXT_SECONDARY};margin:0 0 16px;">'
        f'These skills appear most in jobs that <b>also</b> require AI knowledge — '
        f'they complement AI, not compete with it.</p>',
        unsafe_allow_html=True,
    )

    if not survival_df.empty:
        max_cnt = int(survival_df["cnt"].max()) or 1
        items = []
        for i, (_, row) in enumerate(survival_df.iterrows()):
            pct   = round(row["cnt"] / max_cnt * 100)
            color = PALETTE[i % len(PALETTE)]
            items.append(
                f'<div style="display:flex;align-items:center;gap:10px;'
                f'padding:8px 0;border-bottom:1px solid {BORDER};">'
                f'<span style="font-size:10px;font-weight:800;color:{color};'
                f'min-width:22px;text-align:right;">{i+1}</span>'
                f'<div style="flex:1;">'
                f'<div style="display:flex;justify-content:space-between;'
                f'align-items:center;margin-bottom:3px;">'
                f'<span style="font-size:13px;font-weight:600;color:{TEXT_PRIMARY};">'
                f'{escape(row["name"])}</span>'
                f'<span style="font-size:11px;color:{TEXT_SECONDARY};">'
                f'{int(row["cnt"]):,} jobs</span></div>'
                f'<div style="height:3px;background:{BORDER};border-radius:2px;">'
                f'<div style="height:3px;width:{pct}%;background:{color};'
                f'border-radius:2px;opacity:0.75;"></div></div>'
                f'</div></div>'
            )
        st.markdown(
            f'<div style="background:{CARD};border:1px solid {BORDER};'
            f'border-radius:12px;padding:16px 20px;">'
            + "".join(items) + "</div>",
            unsafe_allow_html=True,
        )

    st.divider()

    # ── SECTION 3: AI-Safe career paths ────────────────────────────────────────
    st.markdown(
        f'<p style="font-size:13px;font-weight:700;letter-spacing:0.08em;'
        f'text-transform:uppercase;color:{TEXT_MUTED};margin:0 0 8px;">'
        f'AI-Safe Career Paths</p>'
        f'<p style="font-size:13px;color:{TEXT_SECONDARY};margin:0 0 16px;">'
        f'Lowest AI disruption + highest demand in our dataset.</p>',
        unsafe_allow_html=True,
    )

    if safe_paths:
        cols = st.columns(min(len(safe_paths), 3))
        palette = [GREEN, CYAN, AMBER]
        for col, path, color in zip(cols, safe_paths, palette):
            with col:
                cat      = str(path.get("role_category", ""))
                label    = _ROLE_LABELS.get(cat, cat.title())
                jc       = int(path.get("job_count", 0))
                ai_pct   = float(path.get("ai_pct") or 0)
                avg_sal  = path.get("avg_salary")
                icon     = _PATH_ICONS.get(cat, "🔧")
                sal_str  = f"${int(avg_sal):,}" if avg_sal and float(avg_sal) > 0 else "Varied"
                st.markdown(
                    f'<div style="background:{color}0f;border:1px solid {color}40;'
                    f'border-radius:12px;padding:20px;height:100%;">'
                    f'<p style="font-size:22px;margin:0 0 8px;">'
                    f'🛡️ {icon}</p>'
                    f'<p style="font-size:15px;font-weight:700;color:{TEXT_PRIMARY};'
                    f'margin:0 0 12px;">{escape(label)}</p>'
                    f'<p style="font-size:12px;color:{TEXT_SECONDARY};margin:0 0 4px;">'
                    f'AI disruption: <b style="color:{GREEN};">{int(ai_pct)}% LOW</b></p>'
                    f'<p style="font-size:12px;color:{TEXT_SECONDARY};margin:0 0 4px;">'
                    f'Avg salary: <b style="color:{GREEN};">{sal_str}</b></p>'
                    f'<p style="font-size:12px;color:{TEXT_SECONDARY};margin:0;">'
                    f'Jobs in DB: <b style="color:{TEXT_PRIMARY};">{jc:,}</b></p>'
                    f'</div>',
                    unsafe_allow_html=True,
                )

    st.divider()

    # ── SECTION 4: Personal risk checker ───────────────────────────────────────
    st.markdown(
        f'<p style="font-size:13px;font-weight:700;letter-spacing:0.08em;'
        f'text-transform:uppercase;color:{TEXT_MUTED};margin:0 0 8px;">'
        f'Personal AI Risk Checker</p>',
        unsafe_allow_html=True,
    )

    job_title_input = st.text_input(
        "Your current job title",
        placeholder="e.g. Software Engineer, Data Analyst, Product Designer…",
        key="radar_title",
    )

    if st.button("Check my AI exposure →", key="radar_check") and job_title_input.strip():
        with st.spinner("Analysing…"):
            matched_cat = _role_category_for_title(job_title_input.strip())

        if not matched_cat:
            st.warning(
                f"Couldn't match **{escape(job_title_input)}** to a category in our DB. "
                "Try a shorter or more generic title.",
                icon="🔍",
            )
        else:
            cat_row = exposure_df[exposure_df["role_category"] == matched_cat]
            if cat_row.empty:
                st.info("Not enough data for this role yet.", icon="📊")
            else:
                row    = cat_row.iloc[0]
                ai_pct = float(row.get("ai_pct") or 0)
                label, color = _disruption_level(ai_pct)
                cat_label = _ROLE_LABELS.get(matched_cat, matched_cat)

                st.markdown(
                    f'<div style="background:{color}12;border:1px solid {color}40;'
                    f'border-radius:12px;padding:20px;margin:12px 0;">'
                    f'<p style="font-size:13px;color:{TEXT_MUTED};margin:0 0 4px;">'
                    f'Matched to: <b style="color:{TEXT_PRIMARY};">{escape(cat_label)}</b></p>'
                    f'<p style="font-size:28px;font-weight:800;color:{color};margin:0 0 4px;">'
                    f'{int(ai_pct)}% AI exposure</p>'
                    f'<p style="font-size:14px;color:{TEXT_SECONDARY};margin:0;">{label}</p>'
                    f'</div>',
                    unsafe_allow_html=True,
                )

                adjacent_label, adjacent_cat = _PIVOT_ADJACENT.get(
                    matched_cat, ("DevOps / Platform", "devops")
                )
                pivot_skills = _pivot_skills_for_category(adjacent_cat)

                if pivot_skills:
                    badges = " ".join(
                        f'<span style="background:{INDIGO}18;border:1px solid {INDIGO}40;'
                        f'border-radius:20px;padding:3px 10px;font-size:12px;'
                        f'font-weight:600;color:{INDIGO};">{escape(s)}</span>'
                        for s in pivot_skills
                    )
                    st.markdown(
                        f'<p style="font-size:13px;color:{TEXT_SECONDARY};margin:12px 0 6px;">'
                        f'People in <b style="color:{TEXT_PRIMARY};">{escape(cat_label)}</b> '
                        f'are moving toward '
                        f'<b style="color:{TEXT_PRIMARY};">{escape(adjacent_label)}</b> '
                        f'which requires:</p>'
                        f'<div style="display:flex;flex-wrap:wrap;gap:6px;">{badges}</div>',
                        unsafe_allow_html=True,
                    )
