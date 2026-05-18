"""
Skill Gap Advisor — tell us your target role, we tell you exactly what to learn.

Layout:
  1. Trending skills strip (fastest growing)
  2. Role selector + current skills input
  3. Analyze button → skill gap results
  4. Priority-ranked skill gap cards
  5. Top 3 learning CTA + navigation
"""

import logging

import streamlit as st

from jobeai.analytics.queries import (
    get_ai_impact_by_role,
    get_fastest_growing_skills,
    get_skill_gap_for_role,
)
from jobeai.dashboard.theme import page_header

logger = logging.getLogger(__name__)


ROLES = [
    "Select a role...",
    "Software Engineer",
    "Senior Python Engineer",
    "Backend Engineer",
    "Frontend Engineer",
    "Full Stack Engineer",
    "Data Engineer",
    "Data Scientist",
    "Data Analyst",
    "ML / AI Engineer",
    "DevOps / Platform Engineer",
    "Cloud Architect",
    "Site Reliability Engineer",
    "Cybersecurity Engineer",
    "Product Manager",
]


def render() -> None:
    page_header(
        "Skill Gap Advisor",
        "Tell us your target role \u2014 we'll tell you "
        "exactly what to learn based on real job data",
        "\U0001f3af",
    )
    try:
        _render_advisor()
    except Exception as e:
        logger.error("Skill Advisor error: %s", e)
        st.error(f"Advisor error: {e}")


def _render_advisor() -> None:
    # ── Trending skills strip ──────────────────────────────────────────────────
    trending = get_fastest_growing_skills(limit=8)
    if trending:
        chips = "".join(
            f'<span style="display:inline-flex;align-items:center;gap:5px;'
            f'background:#F0FDF4;border:1px solid #BBF7D0;border-radius:4px;'
            f'padding:4px 12px;margin:3px;font-size:12px;font-weight:600;'
            f'color:#1D6B48;">'
            f'\u2191 {s["skill"]}'
            f'<span style="font-family:\'DM Mono\',monospace;font-size:10px;'
            f'color:#A8A29E;">{s["trend"]}%</span></span>'
            for s in trending
        )
        st.markdown(
            f'<div style="background:#F7F5F0;border:1px solid #E7E3DC;'
            f'border-radius:8px;padding:10px 14px;margin-bottom:20px;">'
            f'<div style="font-size:9px;font-weight:700;color:#A8A29E;'
            f'letter-spacing:0.12em;text-transform:uppercase;margin-bottom:8px;">'
            f'\U0001f4c8 Fastest growing skills right now</div>'
            f'<div>{chips}</div></div>',
            unsafe_allow_html=True,
        )

    # ── Role selector ──────────────────────────────────────────────────────────
    st.markdown(
        '<div style="font-family:\'Playfair Display\',Georgia,serif;'
        'font-size:20px;font-weight:700;color:#1C1917;margin:20px 0 14px;">'
        'What role are you targeting?</div>',
        unsafe_allow_html=True,
    )

    col1, col2 = st.columns([1, 1])
    with col1:
        target_role = st.selectbox(
            "Target role", ROLES, label_visibility="collapsed",
            key="advisor_role",
        )
    with col2:
        custom_role = st.text_input(
            "Or type a custom role", placeholder="e.g. Rust Developer",
            label_visibility="collapsed", key="advisor_custom_role",
        )

    final_role = custom_role.strip() or (
        target_role if target_role != "Select a role..." else ""
    )

    # ── Skills input ───────────────────────────────────────────────────────────
    st.markdown(
        '<div style="font-family:\'Playfair Display\',Georgia,serif;'
        'font-size:20px;font-weight:700;color:#1C1917;margin:20px 0 14px;">'
        'What skills do you already have?</div>',
        unsafe_allow_html=True,
    )

    current_skills = st.text_area(
        "Your current skills",
        placeholder="Python, SQL, Docker, Git, JavaScript, AWS basics...",
        height=90, label_visibility="collapsed", key="advisor_skills",
    )

    # ── Analyze button ─────────────────────────────────────────────────────────
    if st.button("Analyze My Skill Gap \u2192", type="primary",
                 use_container_width=False, key="advisor_analyze"):
        if not final_role:
            st.warning("Please select or type a target role")
            return

        skills = tuple(
            s.strip()
            for s in current_skills.replace("\n", ",").split(",")
            if s.strip()
        )

        with st.spinner(f"Analyzing {final_role} jobs..."):
            result = get_skill_gap_for_role(final_role, skills)

        st.session_state["advisor_result"] = result
        st.session_state["advisor_role_used"] = final_role

    # ── Render saved result ────────────────────────────────────────────────────
    if st.session_state.get("advisor_result"):
        _render_gap_results(
            st.session_state["advisor_result"],
            st.session_state.get("advisor_role_used", ""),
        )

    # ── AI Readiness Score ─────────────────────────────────────────────────────
    st.markdown("---")
    _render_ai_readiness()


# ── Results rendering ────────────────────────────────────────────────────────

_PRIORITY_CONFIG = {
    "critical":  ("#C8102E", "#FFF5F5", "#FEE2E2", "\U0001f525 Critical"),
    "important": ("#B45309", "#FFFBEB", "#FDE68A", "\u26a1 Important"),
    "useful":    ("#1E40AF", "#EFF6FF", "#BFDBFE", "\u2713 Useful"),
}


def _render_gap_results(result: dict, role: str) -> None:
    gaps = result.get("skill_gaps", [])
    total = result.get("total_jobs", 0)

    if not gaps:
        st.info(f"No skill gap data found for '{role}'. Try a broader role name.")
        return

    # ── Header banner ──────────────────────────────────────────────────────────
    st.markdown(
        f'<div style="background:#F0FDF4;border:1px solid #BBF7D0;'
        f'border-left:4px solid #1D6B48;border-radius:8px;'
        f'padding:14px 18px;margin:20px 0 16px;">'
        f'<div style="font-family:\'Playfair Display\',Georgia,serif;'
        f'font-size:16px;font-weight:700;color:#1D6B48;margin-bottom:4px;">'
        f'Analysis complete \u2014 {total:,} {role} jobs analyzed</div>'
        f'<div style="font-size:12px;color:#57534E;">'
        f'Skills you need most, ranked by how often they appear in job postings.'
        f'</div></div>',
        unsafe_allow_html=True,
    )

    # ── Skill gap cards ────────────────────────────────────────────────────────
    for i, gap in enumerate(gaps[:10]):
        priority = gap.get("priority", "useful")
        color, bg, border, label = _PRIORITY_CONFIG.get(priority, _PRIORITY_CONFIG["useful"])
        pct = gap.get("pct", 0)
        sal = gap.get("salary_k", 0)
        bar_w = min(pct * 1.2, 100)

        sal_html = (
            f'<span style="font-family:\'DM Mono\',monospace;font-size:11px;'
            f'color:#1D6B48;white-space:nowrap;">\u00b7 ${sal}k avg</span>'
            if sal > 0 else ""
        )

        st.markdown(
            f'<div style="background:#FFFFFF;border:1px solid #E7E3DC;'
            f'border-left:3px solid {color};border-radius:8px;'
            f'padding:14px 18px;margin-bottom:8px;display:flex;'
            f'align-items:center;gap:16px;">'
            # rank number
            f'<div style="font-family:\'DM Mono\',monospace;font-size:18px;'
            f'font-weight:700;color:{color};min-width:28px;text-align:center;">'
            f'{i + 1:02d}</div>'
            # content
            f'<div style="flex:1;">'
            f'<div style="display:flex;align-items:center;gap:8px;margin-bottom:6px;">'
            f'<span style="font-family:Outfit,sans-serif;font-size:15px;'
            f'font-weight:700;color:#1C1917;">{gap["skill"]}</span>'
            f'<span style="font-size:10px;font-weight:700;color:{color};'
            f'background:{bg};border:1px solid {border};border-radius:3px;'
            f'padding:1px 7px;">{label}</span></div>'
            # bar + stats
            f'<div style="display:flex;align-items:center;gap:10px;">'
            f'<div style="flex:1;height:5px;background:#F0ECE4;'
            f'border-radius:3px;overflow:hidden;">'
            f'<div style="width:{bar_w}%;height:100%;background:{color};'
            f'border-radius:3px;"></div></div>'
            f'<span style="font-family:\'DM Mono\',monospace;font-size:11px;'
            f'font-weight:600;color:{color};white-space:nowrap;">'
            f'{pct}% of jobs need this</span>'
            f'{sal_html}</div></div></div>',
            unsafe_allow_html=True,
        )

    # ── Top 3 CTA block ───────────────────────────────────────────────────────
    top_3 = [g["skill"] for g in gaps[:3]]
    pills = "".join(
        f"<span style='background:#F7F5F0;color:#1C1917;border-radius:4px;"
        f"padding:6px 16px;font-weight:700;font-size:13px;'>{s}</span>"
        for s in top_3
    )
    st.markdown(
        f'<div style="background:#1C1917;border-radius:12px;'
        f'padding:24px;text-align:center;margin-top:20px;">'
        f'<div style="font-family:\'Playfair Display\',Georgia,serif;'
        f'font-size:20px;font-weight:700;color:#F7F5F0;margin-bottom:8px;">'
        f'Your 3 highest-value skills to learn</div>'
        f'<div style="display:flex;justify-content:center;gap:10px;'
        f'margin:14px 0 20px;flex-wrap:wrap;">{pills}</div>'
        f'<div style="font-size:13px;color:#78716C;">'
        f'Upload your CV to get matched to {total:,} real {role} jobs right now'
        f'</div></div>',
        unsafe_allow_html=True,
    )

    # ── Navigation buttons ─────────────────────────────────────────────────────
    col1, col2 = st.columns(2)
    with col1:
        if st.button("Upload CV \u2192 Find matching jobs",
                     use_container_width=True, key="advisor_to_career"):
            st.session_state["pending_nav"] = "\U0001f3af  My Career Match"
            st.rerun()
    with col2:
        if st.button("Browse all jobs \u2192",
                     use_container_width=True, key="advisor_to_browse"):
            st.session_state["pending_nav"] = "\U0001f50d  Find My Jobs"
            st.rerun()


# ── AI Readiness Score ───────────────────────────────────────────────────────

_VERDICT_CONFIG = {
    "AI-Native":    ("#1D6B48", "#F0FDF4", "#BBF7D0", "\U0001f7e2"),
    "AI-Resilient": ("#1D6B48", "#F0FDF4", "#BBF7D0", "\U0001f7e2"),
    "Adapting":     ("#B45309", "#FFFBEB", "#FDE68A", "\U0001f7e1"),
    "Disrupted":    ("#C8102E", "#FFF5F5", "#FEE2E2", "\U0001f534"),
}

_ACTION_TIPS = {
    "AI-Native":    "You ARE the AI wave. Keep deepening ML/LLM skills.",
    "AI-Resilient": "Strong position. Add AI tooling skills to stay ahead.",
    "Adapting":     "Learn to use AI tools in your workflow now.",
    "Disrupted":    "Pivot: upskill into AI-adjacent or creative roles.",
}

_ROLE_LABELS = {
    "software_engineering": "Software Engineering",
    "data":                 "Data / ML",
    "devops":               "DevOps / Platform",
    "product":              "Product",
    "design":               "Design",
    "other":                "Other",
}


def _render_ai_readiness() -> None:
    st.markdown(
        '<div style="font-family:\'Playfair Display\',Georgia,serif;'
        'font-size:20px;font-weight:700;color:#1C1917;margin:8px 0 4px;">'
        'AI Readiness Score</div>'
        '<div style="font-size:12px;color:#78716C;margin-bottom:16px;">'
        'How AI-proof is each role? Based on real job posting analysis.</div>',
        unsafe_allow_html=True,
    )

    roles = get_ai_impact_by_role()
    if not roles:
        st.info("AI readiness data requires AI extraction to be run first.")
        return

    for r in roles:
        verdict = r["verdict"]
        color, bg, border, dot = _VERDICT_CONFIG.get(verdict, _VERDICT_CONFIG["Adapting"])
        score = r["safety_score"]
        bar_w = min(score, 100)
        role_label = _ROLE_LABELS.get(r["role"], r["role"].replace("_", " ").title())
        med_sal = r["median_salary"]
        sal_str = f"${med_sal // 1000}k median" if med_sal > 0 else ""
        tip = _ACTION_TIPS.get(verdict, "")

        st.markdown(
            f'<div style="background:#FFFFFF;border:1px solid #E7E3DC;'
            f'border-radius:8px;padding:14px 18px;margin-bottom:8px;">'
            # top row: role name + verdict badge + salary
            f'<div style="display:flex;align-items:center;gap:10px;margin-bottom:8px;">'
            f'<span style="font-family:Outfit,sans-serif;font-size:14px;'
            f'font-weight:700;color:#1C1917;flex:1;">{role_label}</span>'
            f'<span style="font-size:10px;font-weight:700;color:{color};'
            f'background:{bg};border:1px solid {border};border-radius:3px;'
            f'padding:2px 8px;">{dot} {verdict}</span>'
            f'{"<span style=" + chr(34) + "font-family:DM Mono,monospace;font-size:11px;color:#78716C;" + chr(34) + ">" + sal_str + "</span>" if sal_str else ""}'
            f'</div>'
            # score bar
            f'<div style="display:flex;align-items:center;gap:10px;">'
            f'<div style="flex:1;height:6px;background:#F0ECE4;'
            f'border-radius:3px;overflow:hidden;">'
            f'<div style="width:{bar_w}%;height:100%;background:{color};'
            f'border-radius:3px;"></div></div>'
            f'<span style="font-family:\'DM Mono\',monospace;font-size:13px;'
            f'font-weight:700;color:{color};">{score}/100</span></div>'
            # action tip
            f'<div style="font-size:11px;color:#78716C;margin-top:6px;">'
            f'\u2192 {tip}</div>'
            f'</div>',
            unsafe_allow_html=True,
        )
