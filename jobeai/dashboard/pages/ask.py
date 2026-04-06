"""
Ask JobeAI — natural-language job market Q&A.

Every answer is DB-backed with numeric evidence.
No hallucination: if the DB has no data, we say so.
"""

import html
import logging

import pandas as pd
import plotly.express as px
import streamlit as st

from jobeai.analytics import ask_engine
from jobeai.dashboard.theme import (
    AMBER, BORDER, CARD, CYAN, GREEN, INDIGO, INDIGO_SOFT,
    PALETTE, ROSE,
    TEXT_MUTED, TEXT_PRIMARY, TEXT_SECONDARY,
    page_header,
)

logger = logging.getLogger(__name__)

# ── Suggested starter questions ───────────────────────────────────────────────
_STARTERS_FALLBACK = [
    "What's the median salary for senior engineers?",
    "Which skills are growing fastest right now?",
    "Who are the top hiring companies?",
    "What percentage of jobs are remote?",
    "Should I learn Kubernetes or Terraform?",
    "How many jobs are in the database?",
    "What does a data engineer earn?",
    "Which roles have the most demand?",
]


@st.cache_data(ttl=300)
def _dynamic_starters() -> list[str]:
    """Build starter questions from live DB data — falls back to static list."""
    try:
        from jobeai.analytics import queries
        starters: list[str] = []

        # Top skill by demand
        skills_df = queries.get_top_skills(3)
        if not skills_df.empty:
            top = str(skills_df.iloc[0]["skill"])
            starters.append(f"How many jobs require {top} right now?")
            if len(skills_df) >= 2:
                s2 = str(skills_df.iloc[1]["skill"])
                starters.append(f"Should I learn {top} or {s2}?")

        # Top hiring company
        companies_df = queries.top_companies(1)
        if not companies_df.empty:
            co = str(companies_df.iloc[0]["name"])
            starters.append(f"What roles is {co} hiring for?")

        # Trending skill
        vel_df = queries.skill_velocity(days=30, limit=3)
        if not vel_df.empty and "velocity_pct" in vel_df.columns:
            rising = vel_df[vel_df["velocity_pct"] > 0]
            if not rising.empty:
                sk = str(rising.iloc[0]["skill"])
                starters.append(f"Why is {sk} trending so fast?")

        # Fill with fallbacks to always show 8 questions
        for q in _STARTERS_FALLBACK:
            if len(starters) >= 8:
                break
            if q not in starters:
                starters.append(q)

        return starters[:8]
    except Exception:
        return _STARTERS_FALLBACK

_INTENT_COLORS = {
    "salary":    AMBER,
    "skills":    CYAN,
    "trending":  GREEN,
    "companies": INDIGO,
    "remote":    CYAN,
    "roles":     INDIGO,
    "count":     TEXT_MUTED,
    "market":    GREEN,
    "advice":    AMBER,
    "general":   TEXT_MUTED,
}

_INTENT_LABELS = {
    "salary":    "Salary Data",
    "skills":    "Skill Demand",
    "trending":  "Trending Skills",
    "companies": "Company Intel",
    "remote":    "Remote Work",
    "roles":     "Role Demand",
    "count":     "Job Count",
    "market":    "Market Pulse",
    "advice":    "Career Advice",
    "general":   "Overview",
}


def _badge(intent: str) -> str:
    color = _INTENT_COLORS.get(intent, TEXT_MUTED)
    label = _INTENT_LABELS.get(intent, intent.title())
    return (
        f'<span style="background:{color}22;color:{color};border:1px solid {color}44;'
        f'border-radius:4px;padding:2px 8px;font-size:10px;font-weight:600;'
        f'text-transform:uppercase;letter-spacing:0.08em;">{html.escape(label)}</span>'
    )


def _render_answer(resp: dict) -> None:
    """Render a structured answer dict to the Streamlit page."""
    intent   = resp.get("intent", "general")
    headline = resp.get("headline", "")
    detail   = resp.get("detail", "")
    evidence = resp.get("evidence", {})
    follow   = resp.get("follow_ups", [])
    chart_df = resp.get("chart_data")
    chart_t  = resp.get("chart_type")
    chart_l  = resp.get("chart_label")
    err      = resp.get("error")

    # ── Answer card ───────────────────────────────────────────────────────────
    st.markdown(
        f"""
        <div style="background:{CARD};border:1px solid {INDIGO}44;
                    border-radius:12px;padding:20px 24px;margin-bottom:16px;">
            <div style="margin-bottom:10px;">{_badge(intent)}</div>
            <div style="font-size:20px;font-weight:700;color:{TEXT_PRIMARY};
                        letter-spacing:-0.02em;margin-bottom:10px;">
                {html.escape(headline)}
            </div>
            <div style="font-size:13px;color:{TEXT_SECONDARY};line-height:1.6;">
                {html.escape(detail)}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if err:
        st.warning(f"Debug: {err}", icon="⚠️")

    # ── Evidence numbers ──────────────────────────────────────────────────────
    ev_items = [
        (k.replace("_", " ").title(), v)
        for k, v in evidence.items()
        if v is not None and k not in ("top_skill", "top_company", "top_role",
                                        "top_new_skill", "top_new_role")
    ]
    if ev_items:
        cols = st.columns(min(len(ev_items), 4))
        for i, (label, val) in enumerate(ev_items[:4]):
            with cols[i % 4]:
                if isinstance(val, float) and val > 1000:
                    display = f"${val/1000:.0f}k" if "salary" in label.lower() or "avg" in label.lower() else f"{val:,.0f}"
                elif isinstance(val, float):
                    display = f"{val:.1f}%"
                elif isinstance(val, int) and val > 999:
                    display = f"{val:,}"
                else:
                    display = str(val)
                st.metric(label, display)

    # ── Chart ─────────────────────────────────────────────────────────────────
    if chart_df is not None and isinstance(chart_df, pd.DataFrame) and not chart_df.empty:
        st.markdown("<div style='height:8px'></div>", unsafe_allow_html=True)

        if chart_t == "bar" and chart_l and chart_l in chart_df.columns:
            name_col = next(
                (c for c in ["skill", "seniority", "role_category", "name", "remote_type"]
                 if c in chart_df.columns),
                chart_df.columns[0],
            )
            plot_df = chart_df[[name_col, chart_l]].dropna().sort_values(chart_l, ascending=False).head(15)
            fig = px.bar(
                plot_df,
                x=name_col, y=chart_l,
                color_discrete_sequence=[INDIGO],
                template="plotly_dark",
            )
            from jobeai.dashboard.theme import chart as _chart
            fig = _chart(fig, height=280)
            fig.update_layout(showlegend=False)
            st.plotly_chart(fig, use_container_width=True)

        elif chart_t == "line" and chart_l and chart_l in chart_df.columns:
            date_col = next(
                (c for c in ["week_start", "day", "date"] if c in chart_df.columns),
                chart_df.columns[0],
            )
            fig = px.line(
                chart_df, x=date_col, y=chart_l,
                color_discrete_sequence=[INDIGO],
                template="plotly_dark",
                markers=True,
            )
            from jobeai.dashboard.theme import chart as _chart
            fig = _chart(fig, height=260)
            fig.update_layout(showlegend=False)
            st.plotly_chart(fig, use_container_width=True)

        elif chart_t == "scatter" and "velocity_pct" in chart_df.columns and "avg_salary" in chart_df.columns:
            name_col = "skill" if "skill" in chart_df.columns else chart_df.columns[0]
            fig = px.scatter(
                chart_df.head(20),
                x="velocity_pct", y="avg_salary",
                text=name_col,
                color_discrete_sequence=[CYAN],
                template="plotly_dark",
                labels={"velocity_pct": "30-day velocity (%)", "avg_salary": "Avg salary (USD)"},
            )
            fig.update_traces(textposition="top center", marker_size=10)
            fig.update_yaxes(tickformat="$,.0f")
            fig.add_vline(x=0, line_color="#374151", line_width=1)
            from jobeai.dashboard.theme import chart as _chart
            fig = _chart(fig, height=320)
            fig.update_layout(showlegend=False)
            st.plotly_chart(fig, use_container_width=True)

    # ── Source transparency note ──────────────────────────────────────────────
    st.markdown(
        f'<p style="font-size:11px;color:{TEXT_MUTED};margin:8px 0 0;">'
        f'📊 Answer generated from live job database — no AI hallucination. '
        f'<a href="/data-status" style="color:{INDIGO};text-decoration:none;">'
        f'View data sources →</a></p>',
        unsafe_allow_html=True,
    )

    # ── Follow-up suggestions ────────────────────────────────────────────────
    if follow:
        st.markdown(
            f'<p style="font-size:12px;color:{TEXT_MUTED};margin:16px 0 8px;'
            f'font-weight:600;text-transform:uppercase;letter-spacing:0.08em;">Ask a follow-up</p>',
            unsafe_allow_html=True,
        )
        cols = st.columns(len(follow))
        for i, fq in enumerate(follow):
            with cols[i]:
                if st.button(fq, key=f"followup_{i}_{fq[:20]}", use_container_width=True):
                    st.session_state["ask_question"] = fq
                    st.rerun()


def render() -> None:
    page_header("Ask JobeAI", "Real answers from real data — no hallucination, ever.")

    # ── Conversation history ──────────────────────────────────────────────────
    if "ask_history" not in st.session_state:
        st.session_state["ask_history"] = []   # list of (question, response_dict)
    if "ask_question" not in st.session_state:
        st.session_state["ask_question"] = ""

    # ── Search bar ────────────────────────────────────────────────────────────
    with st.form("ask_form", clear_on_submit=True):
        col_in, col_btn = st.columns([5, 1])
        with col_in:
            question = st.text_input(
                "Ask anything about the job market",
                value=st.session_state["ask_question"],
                placeholder="e.g. What's the average salary for a senior data engineer in the US?",
                label_visibility="collapsed",
            )
        with col_btn:
            submitted = st.form_submit_button("Ask →", use_container_width=True, type="primary")

    # ── Starter suggestions (show only when no history) ──────────────────────
    if not st.session_state["ask_history"] and not submitted:
        starters = _dynamic_starters()
        st.markdown(
            f'<p style="font-size:12px;color:{TEXT_MUTED};margin:4px 0 10px;'
            f'font-weight:600;text-transform:uppercase;letter-spacing:0.08em;">Try asking…</p>',
            unsafe_allow_html=True,
        )
        rows = [starters[:4], starters[4:]]
        for row in rows:
            cols = st.columns(4)
            for i, sq in enumerate(row):
                with cols[i]:
                    if st.button(sq, key=f"starter_{sq[:20]}", use_container_width=True):
                        st.session_state["ask_question"] = sq
                        st.rerun()

    # ── Process new question ──────────────────────────────────────────────────
    if submitted and question and question.strip():
        st.session_state["ask_question"] = ""
        with st.spinner("Querying the database…"):
            resp = ask_engine.answer(question.strip())
        # Prepend so newest is at top
        st.session_state["ask_history"].insert(0, (question.strip(), resp))

    # ── Render history ────────────────────────────────────────────────────────
    if st.session_state["ask_history"]:
        if len(st.session_state["ask_history"]) > 1:
            col_clear, _ = st.columns([1, 5])
            with col_clear:
                if st.button("Clear history", type="secondary"):
                    st.session_state["ask_history"] = []
                    st.rerun()

        for q, resp in st.session_state["ask_history"]:
            # Question bubble
            st.markdown(
                f"""
                <div style="display:flex;justify-content:flex-end;margin:16px 0 6px;">
                    <div style="background:{INDIGO_SOFT};border:1px solid {INDIGO}44;
                                border-radius:10px 10px 2px 10px;
                                padding:10px 16px;max-width:70%;
                                font-size:14px;color:{TEXT_PRIMARY};font-weight:500;">
                        {html.escape(q)}
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            _render_answer(resp)
            st.markdown("<hr>", unsafe_allow_html=True)
