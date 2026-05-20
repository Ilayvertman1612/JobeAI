"""
Beat the ATS — ATS Keyword Intelligence.

Shows the exact keywords that appear most frequently in real job postings
for a target role. Users paste these into their resume to beat ATS filters.
"""

import logging

import streamlit as st

from jobeai.analytics.queries import get_ats_keywords
from jobeai.dashboard.theme import page_header

logger = logging.getLogger(__name__)

_POPULAR_ROLES = [
    "Select a role...",
    "Software Engineer",
    "Senior Python Engineer",
    "Data Engineer",
    "Data Scientist",
    "ML / AI Engineer",
    "DevOps Engineer",
    "Cloud Engineer",
    "Backend Engineer",
    "Frontend Engineer",
    "Full Stack Engineer",
    "Product Manager",
    "Cybersecurity Engineer",
    "Site Reliability Engineer",
]

_PRIORITY_STYLES = {
    "must_have":    ("#C8102E", "#FFF5F5", "#FEE2E2", "\U0001f534"),
    "important":    ("#B45309", "#FFFBEB", "#FDE68A", "\U0001f7e1"),
    "nice_to_have": ("#A8A29E", "#F7F5F0", "#E7E3DC", "\u26aa"),
}


def render() -> None:
    try:
        _render_content()
    except Exception as exc:
        st.error(f"ATS Helper error: {exc}")


def _render_content() -> None:
    page_header(
        "Beat the ATS",
        "See exactly which keywords recruiters and algorithms are scanning for "
        "— based on real job postings",
        "\U0001f3af",
    )

    # ── Explainer banner ──────────────────────────────────────────────────────
    st.markdown("""
<div style="
    background:#FFF5F5;
    border:1px solid #FEE2E2;
    border-left:4px solid #C8102E;
    border-radius:8px;
    padding:14px 18px;
    margin-bottom:24px;">
  <div style="
      font-family:'Playfair Display',Georgia,serif;
      font-size:16px;font-weight:700;
      color:#1C1917;margin-bottom:6px;">
    Why this matters
  </div>
  <div style="
      font-family:Outfit,sans-serif;
      font-size:13px;color:#57534E;
      line-height:1.6;">
    75% of resumes are rejected by ATS software before a human ever sees them.
    The fix is simple — use the exact keywords that appear in real job postings
    for your target role. This tool shows you exactly what those keywords are.
    <strong style="color:#1C1917;">Based on real data. Not guesses.</strong>
  </div>
</div>
    """, unsafe_allow_html=True)

    # ── Role input ────────────────────────────────────────────────────────────
    st.markdown("""
<div style="
    font-family:'Playfair Display',Georgia,serif;
    font-size:18px;font-weight:700;
    color:#1C1917;margin-bottom:12px;">
  What role are you targeting?
</div>
    """, unsafe_allow_html=True)

    col1, col2 = st.columns([2, 1])
    with col1:
        role_select = st.selectbox(
            "Role", _POPULAR_ROLES,
            label_visibility="collapsed",
            key="ats_role_select",
        )
    with col2:
        role_custom = st.text_input(
            "Or type",
            placeholder="Custom role...",
            label_visibility="collapsed",
            key="ats_role_custom",
        )

    role = role_custom.strip() or (
        role_select if role_select != "Select a role..." else ""
    )

    if st.button("Analyze Keywords \u2192", type="primary", key="ats_analyze"):
        if not role:
            st.warning("Please select or type a target role.")
            return
        with st.spinner(f"Scanning real {role} job postings..."):
            data = get_ats_keywords(role)
        if not data.get("total_jobs"):
            st.info(
                f"No data found for '{role}'. "
                "Try a broader title like 'Software Engineer' or 'Data'."
            )
            return
        st.session_state["ats_result"] = data

    result = st.session_state.get("ats_result")
    if result and result.get("total_jobs", 0) > 0:
        _render_results(result)


def _render_results(data: dict) -> None:
    total  = data.get("total_jobs", 0)
    role   = data.get("role", "")
    skills = data.get("skills", [])
    tools  = data.get("tools", [])
    verbs  = data.get("verbs", [])

    # ── Success banner ────────────────────────────────────────────────────────
    st.markdown(f"""
<div style="
    background:#F0FDF4;
    border:1px solid #BBF7D0;
    border-left:4px solid #1D6B48;
    border-radius:8px;
    padding:12px 18px;
    margin:20px 0 16px;">
  <div style="
      font-family:'DM Mono',monospace;
      font-size:13px;font-weight:700;
      color:#1D6B48;">
    Analyzed {total:,} real {role} job postings
  </div>
  <div style="
      font-family:Outfit,sans-serif;
      font-size:12px;color:#57534E;
      margin-top:4px;">
    These are the exact keywords ATS systems and recruiters are scanning for.
    Add the relevant ones to your resume.
  </div>
</div>
    """, unsafe_allow_html=True)

    # ── Priority legend ───────────────────────────────────────────────────────
    st.markdown("""
<div style="
    display:flex;gap:12px;
    flex-wrap:wrap;
    margin-bottom:20px;">
  <span style="font-size:11px;color:#C8102E;
    font-family:DM Mono,monospace;font-weight:600;">
    \U0001f534 Must-have (>40% of jobs)
  </span>
  <span style="font-size:11px;color:#B45309;
    font-family:DM Mono,monospace;font-weight:600;">
    \U0001f7e1 Important (>20% of jobs)
  </span>
  <span style="font-size:11px;color:#A8A29E;
    font-family:DM Mono,monospace;font-weight:600;">
    \u26aa Nice-to-have (<20% of jobs)
  </span>
</div>
    """, unsafe_allow_html=True)

    # ── Core Skills ───────────────────────────────────────────────────────────
    if skills:
        st.markdown("""
<div style="
    font-family:'Playfair Display',Georgia,serif;
    font-size:17px;font-weight:700;
    color:#1C1917;margin:20px 0 12px;">
  Core Skills
  <span style="
      font-family:Outfit,sans-serif;
      font-size:12px;font-weight:400;
      color:#78716C;margin-left:8px;">
    Add these to your Skills section
  </span>
</div>
        """, unsafe_allow_html=True)

        for skill in skills:
            priority = skill.get("priority", "nice_to_have")
            color, bg, border, dot = _PRIORITY_STYLES.get(
                priority, _PRIORITY_STYLES["nice_to_have"]
            )
            pct = skill.get("pct", 0)
            bar = min(pct * 1.2, 100)

            st.markdown(f"""
<div style="
    background:{bg};
    border:1px solid {border};
    border-left:3px solid {color};
    border-radius:6px;
    padding:10px 16px;
    margin-bottom:6px;
    display:flex;
    align-items:center;
    gap:16px;">
  <div style="
      font-family:Outfit,sans-serif;
      font-size:14px;font-weight:700;
      color:#1C1917;min-width:160px;">
    {skill['name']}
  </div>
  <div style="
      flex:1;height:5px;
      background:#E7E3DC;
      border-radius:3px;
      overflow:hidden;">
    <div style="
        width:{bar}%;height:100%;
        background:{color};
        border-radius:3px;">
    </div>
  </div>
  <div style="
      font-family:'DM Mono',monospace;
      font-size:12px;font-weight:700;
      color:{color};white-space:nowrap;">
    {dot} {pct}% of jobs
  </div>
</div>
            """, unsafe_allow_html=True)

    # ── Tools & Technologies ──────────────────────────────────────────────────
    if tools:
        st.markdown("""
<div style="
    font-family:'Playfair Display',Georgia,serif;
    font-size:17px;font-weight:700;
    color:#1C1917;margin:28px 0 12px;">
  Tools & Technologies
  <span style="
      font-family:Outfit,sans-serif;
      font-size:12px;font-weight:400;
      color:#78716C;margin-left:8px;">
    Add these to your Tech Stack section
  </span>
</div>
        """, unsafe_allow_html=True)

        chips = "".join(
            f'<span style="'
            f"display:inline-flex;align-items:center;gap:6px;"
            f"background:#FFFFFF;border:1px solid #D5CFC5;"
            f"border-radius:4px;padding:6px 14px;margin:4px;"
            f"font-family:DM Mono,monospace;"
            f'font-size:11px;font-weight:500;color:#1C1917;">'
            f'{t["name"]}'
            f'<span style="color:#A8A29E;font-size:10px;">'
            f'{t["pct"]}%</span></span>'
            for t in tools
        )
        st.markdown(
            f'<div style="margin-bottom:16px;">{chips}</div>',
            unsafe_allow_html=True,
        )

    # ── Action Verbs ──────────────────────────────────────────────────────────
    if verbs:
        st.markdown("""
<div style="
    font-family:'Playfair Display',Georgia,serif;
    font-size:17px;font-weight:700;
    color:#1C1917;margin:28px 0 12px;">
  Action Verbs
  <span style="
      font-family:Outfit,sans-serif;
      font-size:12px;font-weight:400;
      color:#78716C;margin-left:8px;">
    Use these to start your bullet points
  </span>
</div>
        """, unsafe_allow_html=True)

        verb_chips = "".join(
            f'<span style="'
            f"background:#F0ECE4;border:1px solid #E7E3DC;"
            f"border-radius:4px;padding:5px 12px;margin:4px;"
            f"display:inline-flex;font-family:DM Mono,monospace;"
            f'font-size:11px;font-weight:500;color:#57534E;">'
            f'{v["name"].title()}</span>'
            for v in verbs
        )
        st.markdown(
            f'<div style="margin-bottom:16px;">{verb_chips}</div>',
            unsafe_allow_html=True,
        )

    # ── Copy-ready keyword list ───────────────────────────────────────────────
    all_keywords = (
        [s["name"] for s in skills[:15]]
        + [t["name"] for t in tools[:8]]
        + [v["name"].title() for v in verbs[:8]]
    )
    keywords_str = " \u00b7 ".join(all_keywords)

    st.markdown(f"""
<div style="
    background:#1C1917;
    border-radius:10px;
    padding:20px 22px;
    margin-top:28px;">
  <div style="
      font-family:'Playfair Display',Georgia,serif;
      font-size:16px;font-weight:700;
      color:#F7F5F0;margin-bottom:8px;">
    Your keyword list — ready to paste
  </div>
  <div style="
      font-family:'DM Mono',monospace;
      font-size:11px;
      line-height:1.8;
      background:#F7F5F0;
      color:#1C1917;
      border-radius:6px;
      padding:12px 16px;
      margin:10px 0 16px;">
    {keywords_str}
  </div>
  <div style="
      font-family:Outfit,sans-serif;
      font-size:12px;color:#78716C;">
    Copy these into your resume's Skills section and naturally weave them into
    your experience bullet points. ATS systems will find them. Humans will
    understand them. You will get interviews.
  </div>
</div>
    """, unsafe_allow_html=True)

    # ── CTAs ──────────────────────────────────────────────────────────────────
    st.markdown('<div style="height:16px;"></div>', unsafe_allow_html=True)
    col1, col2 = st.columns(2)
    with col1:
        if st.button(
            "Upload CV \u2192 Check your match \u2192",
            use_container_width=True,
            key="ats_to_career",
        ):
            st.session_state["pending_nav"] = "\U0001f3af  My Career Match"
            st.rerun()
    with col2:
        if st.button(
            "Browse matching jobs \u2192",
            use_container_width=True,
            key="ats_to_browse",
        ):
            st.session_state["browse_search_q"] = role
            st.session_state["pending_nav"] = "\U0001f50d  Find My Jobs"
            st.rerun()
