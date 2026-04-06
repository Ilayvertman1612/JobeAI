"""
Career Intelligence — merged Skill Gap + Career Coach.

3-step journey:
  Step 1 — Your Profile   (CV input, role/seniority/salary targets)
  Step 2 — Your Analysis  (score, matched skills, priority gaps)
  Step 3 — Your Action Plan (job matches, 30-day plan, next move)

Uses the existing analytics.coach engine for AI extraction + job
scoring, and analytics.queries for market data.
"""

from __future__ import annotations

import io
import logging
import time
from urllib.parse import quote_plus

import streamlit as st

from jobeai.analytics.coach import extract_cv_profile, match_jobs
from jobeai.analytics.queries import (
    jobs_for_scoring, get_top_skills, get_skill_salary_impact,
    overview_metrics, top_skills_for_role,
)
from jobeai.config.settings import get_settings
from jobeai.dashboard.theme import (
    AMBER, BORDER, CARD, CYAN, GREEN, INDIGO, INDIGO_SOFT,
    ROSE, TEXT_MUTED, TEXT_PRIMARY, TEXT_SECONDARY,
    page_header, section_header,
)

logger = logging.getLogger(__name__)

# ── Constants ──────────────────────────────────────────────────────────────────

_ROLE_OPTIONS = [
    ("all",                  "All Roles"),
    ("software_engineering", "Software Engineering"),
    ("data",                 "Data / Analytics"),
    ("devops",               "DevOps"),
    ("ai_ml",                "AI / ML"),
    ("product",              "Product"),
    ("design",               "Design / UX"),
    ("security",             "Security"),
    ("other",                "Other"),
]

_SENIORITY_OPTIONS = ["Any", "Junior", "Mid", "Senior", "Staff", "Principal"]

_COLORS = ["#6366f1", "#10b981", "#f59e0b", "#ef4444", "#8b5cf6", "#06b6d4"]


# ── OpenAI error helper ────────────────────────────────────────────────────────

def _show_openai_error(exc: Exception) -> None:
    try:
        from openai import RateLimitError, AuthenticationError, APIConnectionError
        if isinstance(exc, RateLimitError):
            st.error("OpenAI credits exhausted. Add credits at platform.openai.com.", icon="❌")
            return
        if isinstance(exc, AuthenticationError):
            st.error("Invalid API key. Check OPENAI_API_KEY in your .env file.", icon="❌")
            return
        if isinstance(exc, APIConnectionError):
            st.error("Could not reach OpenAI. Check your internet connection.", icon="❌")
            return
    except ImportError:
        pass
    msg = str(exc).lower()
    if "quota" in msg or "insufficient_quota" in msg:
        st.error("OpenAI credits exhausted. Add credits at platform.openai.com.", icon="❌")
    elif "invalid_api_key" in msg or "authentication" in msg:
        st.error("Invalid API key. Check OPENAI_API_KEY in your .env file.", icon="❌")
    else:
        st.error(f"Could not reach OpenAI: {exc}", icon="❌")


# ── Progress bar ───────────────────────────────────────────────────────────────

def _progress_bar(active: int) -> None:
    """Render the 3-step progress indicator."""
    steps = ["1 · Your Profile", "2 · Analysis", "3 · Action Plan"]
    radii = [
        "border-radius:8px 0 0 8px;",
        "",
        "border-radius:0 8px 8px 0;",
    ]
    parts = []
    for i, (label, radius) in enumerate(zip(steps, radii), start=1):
        if i == active:
            bg, fg = "#6366f1", "white"
        elif i < active:
            bg, fg = "#1d4ed8", "#93c5fd"
        else:
            bg, fg = "#21262d", "#484f58"
        parts.append(
            f'<div style="flex:1;text-align:center;padding:10px;font-size:12px;'
            f'background:{bg};color:{fg};{radius}font-weight:600;">{label}</div>'
        )
    st.markdown(
        f'<div style="display:flex;gap:0;margin-bottom:32px;">{"".join(parts)}</div>',
        unsafe_allow_html=True,
    )


# ── Step 1 — Profile input ─────────────────────────────────────────────────────

def _step1() -> None:
    _progress_bar(1)

    tab_pdf, tab_paste = st.tabs(["📄 Upload PDF", "✏️ Paste CV"])

    with tab_pdf:
        uploaded = st.file_uploader(
            "Upload your CV or resume",
            type=["pdf"],
            help="Never stored · Sent to OpenAI · Deleted after analysis",
        )
        if uploaded:
            try:
                import pdfplumber
                with pdfplumber.open(io.BytesIO(uploaded.read())) as pdf:
                    cv_text = "\n".join(
                        page.extract_text() or "" for page in pdf.pages
                    )
                if cv_text.strip():
                    st.success(f"Extracted {len(cv_text):,} characters from PDF.")
                    st.session_state["ci_cv"] = cv_text
                else:
                    st.warning(
                        "Could not extract text from this PDF. Try the Paste CV tab.",
                        icon="⚠️",
                    )
            except Exception as exc:
                st.error(f"PDF read failed: {exc}", icon="❌")

    with tab_paste:
        cv_input = st.text_area(
            "Paste your CV, LinkedIn summary, or list your skills",
            height=250,
            placeholder=(
                "Example:\n\n"
                "Junior / Entry-level Software Developer\n"
                "Python, JavaScript, React, SQL, Git, Docker\n"
                "Built 3 personal projects, contributed to open source\n"
                "B.Sc. Computer Science — graduating 2025"
            ),
            value=st.session_state.get("ci_cv", ""),
            label_visibility="collapsed",
        )
        if cv_input.strip():
            st.session_state["ci_cv"] = cv_input

    st.markdown("<br>", unsafe_allow_html=True)

    col1, col2 = st.columns(2)
    with col1:
        role_labels  = [label for _, label in _ROLE_OPTIONS]
        role_values  = [val   for val, _   in _ROLE_OPTIONS]
        target_role_label = st.selectbox("Target role", role_labels, key="ci_role_sel")
        target_role_val   = role_values[role_labels.index(target_role_label)]

    with col2:
        target_seniority = st.selectbox(
            "Your seniority", _SENIORITY_OPTIONS, index=1, key="ci_sen_sel"
        )

    salary_target = st.slider(
        "Target salary (annual)",
        min_value=40_000,
        max_value=300_000,
        value=st.session_state.get("ci_salary", 70_000),
        step=5_000,
        format="$%d",
    )

    cv_ready = bool(st.session_state.get("ci_cv", "").strip())
    if cv_ready:
        n = len(st.session_state["ci_cv"])
        st.markdown(
            f'<p style="font-size:12px;color:#10b981;margin:8px 0 0;">'
            f'{n:,} characters ready</p>',
            unsafe_allow_html=True,
        )

    st.markdown("<br>", unsafe_allow_html=True)

    if st.button(
        "Analyze My Profile →",
        use_container_width=True,
        disabled=not cv_ready,
        type="primary",
    ):
        st.session_state["ci_role"]      = target_role_val
        st.session_state["ci_role_label"] = target_role_label
        st.session_state["ci_seniority"] = target_seniority
        st.session_state["ci_salary"]    = salary_target
        st.session_state["ci_step"]      = 2
        st.rerun()


# ── Step 2 — Analysis ──────────────────────────────────────────────────────────

def _step2() -> None:
    _progress_bar(2)

    cv_text       = st.session_state.get("ci_cv", "")
    target_role   = st.session_state.get("ci_role", "all")
    role_label    = st.session_state.get("ci_role_label", "All Roles")
    seniority     = st.session_state.get("ci_seniority", "Mid")
    salary_target = float(st.session_state.get("ci_salary", 120_000))

    # ── Loading sequence ────────────────────────────────────────────────────────
    try:
        total_jobs = overview_metrics().get("total_jobs", 0)
    except Exception:
        total_jobs = 0

    progress_bar = st.progress(0)
    status_slot  = st.empty()

    loading_steps = [
        (15,  "Reading your profile..."),
        (35,  "Extracting your skills with AI..."),
        (55,  f"Scanning {total_jobs:,} job postings..."),
        (75,  "Calculating your market position..."),
        (90,  "Finding your best job matches..."),
        (100, "Analysis complete!"),
    ]

    # Run AI extraction while showing first two progress steps
    for pct, msg in loading_steps[:2]:
        progress_bar.progress(pct)
        status_slot.markdown(
            f'<p style="color:#8b949e;font-size:14px;">{msg}</p>',
            unsafe_allow_html=True,
        )
        time.sleep(0.3)

    # ── GPT CV extraction ───────────────────────────────────────────────────────
    try:
        api_key = get_settings().openai_api_key
        profile = extract_cv_profile(cv_text, api_key)
    except Exception as exc:
        progress_bar.empty()
        status_slot.empty()
        _show_openai_error(exc)
        if st.button("← Back", key="back_ai_err"):
            st.session_state["ci_step"] = 1
            st.rerun()
        return

    user_skills: list[str] = profile.get("skills") or []
    if not user_skills:
        progress_bar.empty()
        status_slot.empty()
        st.warning(
            "No skills found — try adding more detail (job titles, tools, frameworks).",
            icon="⚠️",
        )
        if st.button("← Back", key="back_no_skills"):
            st.session_state["ci_step"] = 1
            st.rerun()
        return

    # Remaining loading steps (visual only)
    for pct, msg in loading_steps[2:]:
        progress_bar.progress(pct)
        status_slot.markdown(
            f'<p style="color:#8b949e;font-size:14px;">{msg}</p>',
            unsafe_allow_html=True,
        )
        time.sleep(0.35)

    progress_bar.empty()
    status_slot.empty()

    # ── Market comparison ───────────────────────────────────────────────────────
    try:
        market_df = top_skills_for_role(target_role, limit=20)
    except Exception:
        market_df = __import__("pandas").DataFrame()

    try:
        impact_rows = get_skill_salary_impact(limit=50)
        salary_map  = {r["skill"]: float(r["avg_salary"]) for r in impact_rows}
        overall_avg = sum(salary_map.values()) / max(len(salary_map), 1)
    except Exception:
        salary_map  = {}
        overall_avg = 0.0

    user_lower   = {s.lower() for s in user_skills}
    market_skills: list[dict] = []
    if not market_df.empty:
        for _, row in market_df.iterrows():
            market_skills.append({
                "name": str(row["skill"]),
                "pct":  round(float(row.get("pct", 0))),
            })

    matched = [s for s in market_skills if s["name"].lower() in user_lower]
    gaps    = [s for s in market_skills if s["name"].lower() not in user_lower]
    score   = min(round(len(matched) / max(len(market_skills), 20) * 100), 99)

    # ── Persist to session ──────────────────────────────────────────────────────
    st.session_state["ci_profile"]  = profile
    st.session_state["ci_skills"]   = user_skills
    st.session_state["ci_matched"]  = matched
    st.session_state["ci_gaps"]     = gaps
    st.session_state["ci_score"]    = score
    # Cross-page session keys
    st.session_state["user_skills"]   = user_skills
    st.session_state["user_role"]     = target_role if target_role != "all" else None
    st.session_state["top_gap_skill"] = gaps[0]["name"] if gaps else None

    # ── Score card ──────────────────────────────────────────────────────────────
    score_color = "#10b981" if score >= 70 else ("#f59e0b" if score >= 45 else "#6366f1")
    verdict     = "Strong Match" if score >= 70 else ("Building Up" if score >= 45 else "Early Stage")
    subtitle    = (
        "You're competitive for this role"     if score >= 70 else
        "Focus on the priority gaps below"     if score >= 45 else
        "Great time to start building"
    )

    col_score, col_matched, col_gaps_col = st.columns(3)

    with col_score:
        st.markdown(
            f'<div style="background:#0d1117;border:1px solid #21262d;'
            f'border-left:4px solid {score_color};border-radius:12px;'
            f'padding:24px;text-align:center;">'
            f'<p style="font-size:11px;color:#484f58;font-weight:600;'
            f'letter-spacing:0.08em;text-transform:uppercase;margin:0 0 8px;">Market Match Score</p>'
            f'<div style="font-size:64px;font-weight:800;color:{score_color};'
            f'letter-spacing:-3px;line-height:1;">{score}<span style="font-size:32px;">%</span></div>'
            f'<p style="font-size:15px;font-weight:600;color:#e6edf3;margin:8px 0 4px;">{verdict}</p>'
            f'<p style="font-size:12px;color:#8b949e;margin:0;">{subtitle}</p>'
            f'<p style="font-size:11px;color:#6b7280;margin-top:10px;">'
            f'Matched {len(matched)}/{len(market_skills)} market skills</p>'
            f'</div>',
            unsafe_allow_html=True,
        )

    with col_matched:
        rows_html = ""
        for s in matched[:8]:
            pct = s.get("pct", 0)
            rows_html += (
                f'<div style="display:flex;align-items:center;gap:8px;margin-bottom:7px;">'
                f'<span style="font-size:13px;color:#e6edf3;flex:1;font-weight:500;">{s["name"]}</span>'
                f'<span style="font-size:11px;color:#10b981;font-weight:600;">{pct}%</span>'
                f'</div>'
                f'<div style="height:3px;background:#21262d;border-radius:2px;margin-bottom:7px;">'
                f'<div style="height:3px;width:{min(pct * 3, 100)}%;'
                f'background:linear-gradient(90deg,#065f46,#10b981);border-radius:2px;"></div>'
                f'</div>'
            )
        empty_msg = (
            '<p style="font-size:12px;color:#484f58;font-style:italic;">None matched yet.</p>'
            if not matched else ""
        )
        st.markdown(
            f'<div style="background:#0d1117;border:1px solid #10b98133;'
            f'border-left:4px solid #10b981;border-radius:12px;padding:20px;">'
            f'<p style="font-size:11px;color:#484f58;font-weight:600;letter-spacing:0.08em;'
            f'text-transform:uppercase;margin:0 0 12px;">Your Strengths ({len(matched)})</p>'
            f'{rows_html}{empty_msg}</div>',
            unsafe_allow_html=True,
        )

    with col_gaps_col:
        gap_rows_html = ""
        for i, s in enumerate(gaps[:6], 1):
            boost = salary_map.get(s["name"], 0)
            boost_str = (
                f'+${int((boost - overall_avg) / 1000)}k salary'
                if boost > overall_avg + 5000 else ""
            )
            pct = s.get("pct", 0)
            gap_rows_html += (
                f'<div style="display:flex;justify-content:space-between;'
                f'align-items:center;padding:8px 0;border-bottom:1px solid #21262d;">'
                f'<div>'
                f'<div style="font-size:13px;color:#e6edf3;font-weight:500;">#{i} {s["name"]}</div>'
                f'<div style="font-size:11px;color:#8b949e;">In {pct}% of {role_label} jobs</div>'
                f'</div>'
                + (
                    f'<span style="font-size:11px;color:#10b981;font-weight:700;">{boost_str}</span>'
                    if boost_str else ""
                )
                + f'</div>'
            )
        empty_gap = (
            '<p style="font-size:12px;color:#10b981;">No gaps — great coverage!</p>'
            if not gaps else ""
        )
        st.markdown(
            f'<div style="background:#0d1117;border:1px solid #ef444433;'
            f'border-left:4px solid #ef4444;border-radius:12px;padding:20px;">'
            f'<p style="font-size:11px;color:#484f58;font-weight:600;letter-spacing:0.08em;'
            f'text-transform:uppercase;margin:0 0 12px;">Priority Gaps ({len(gaps)})</p>'
            f'{gap_rows_html}{empty_gap}</div>',
            unsafe_allow_html=True,
        )

    st.markdown("<br>", unsafe_allow_html=True)

    col_back, col_next = st.columns([1, 3])
    with col_back:
        if st.button("← Back", use_container_width=True, key="step2_back"):
            st.session_state["ci_step"] = 1
            st.rerun()
    with col_next:
        if st.button(
            "See My Job Matches & Action Plan →",
            use_container_width=True,
            type="primary",
            key="step2_next",
        ):
            st.session_state["ci_step"] = 3
            st.rerun()


# ── Step 3 — Action plan ───────────────────────────────────────────────────────

def _step3() -> None:
    _progress_bar(3)

    score         = st.session_state.get("ci_score", 0)
    gaps          = st.session_state.get("ci_gaps",  [])
    matched       = st.session_state.get("ci_matched", [])
    profile       = st.session_state.get("ci_profile", {})
    user_skills   = st.session_state.get("ci_skills",  [])
    role_label    = st.session_state.get("ci_role_label", "All Roles")
    target_role   = st.session_state.get("ci_role", "all")
    seniority_raw = st.session_state.get("ci_seniority", "Any")
    salary_target = float(st.session_state.get("ci_salary", 120_000))
    top_gap       = gaps[0] if gaps else None

    # ── "Your Next Move" callout ────────────────────────────────────────────────
    if score >= 75:
        next_move  = (
            f"You're ready to apply now. Your score of {score}% puts you in the "
            f"top tier for {role_label} roles. Focus on the job matches below."
        )
        next_color = "#10b981"
    elif top_gap:
        next_move  = (
            f"Learn {top_gap['name']} next. It appears in "
            f"{top_gap.get('pct', 0)}% of {role_label} jobs and is your "
            f"highest-impact gap. Estimated time to learn: 2–4 weeks."
        )
        next_color = "#6366f1"
    else:
        next_move  = "Keep building — you're on the right track."
        next_color = AMBER

    st.markdown(
        f'<div style="background:rgba(99,102,241,0.06);'
        f'border:1px solid rgba(99,102,241,0.22);border-radius:12px;'
        f'padding:20px 24px;margin-bottom:28px;">'
        f'<p style="font-size:11px;font-weight:700;color:{next_color};'
        f'text-transform:uppercase;letter-spacing:0.08em;margin:0 0 8px;">Your Next Move</p>'
        f'<p style="font-size:15px;color:#e6edf3;line-height:1.7;font-weight:500;margin:0;">'
        f'{next_move}</p>'
        f'</div>',
        unsafe_allow_html=True,
    )

    # ── Job matches ─────────────────────────────────────────────────────────────
    st.markdown(
        section_header("Your Best Job Matches", "Scored against your CV — highest overlap first"),
        unsafe_allow_html=True,
    )

    with st.spinner("Loading job matches…"):
        try:
            jobs_df = jobs_for_scoring(limit=300)
        except Exception as exc:
            st.error(f"Could not load jobs: {exc}", icon="❌")
            jobs_df = __import__("pandas").DataFrame()

    seniority_for_match = (
        seniority_raw.lower() if seniority_raw.lower() != "any" else None
    )
    user_skill_set = set(user_skills)

    try:
        top_matches = match_jobs(
            user_skill_set,
            jobs_df,
            top_n=10,
            user_seniority=seniority_for_match,
            user_role_targets=profile.get("role_types") or [],
            user_salary_target=salary_target,
        )
    except Exception as exc:
        logger.warning("match_jobs failed: %s", exc)
        top_matches = []

    # Persist top matches cross-page
    if top_matches:
        st.session_state["coach_top_matches"] = [
            {"title": j.get("title", ""), "company": j.get("company_name", ""), "score": j.get("score", 0)}
            for j in top_matches
        ]

    if not top_matches or all(j.get("score", 0) == 0 for j in top_matches):
        st.info(
            "No skill-tagged jobs found. Run the pipeline to populate job-skill links.",
            icon="ℹ️",
        )
    else:
        for job in top_matches:
            job_score  = job.get("score", 0)
            company    = str(job.get("company_name", "") or "?")
            title      = str(job.get("title", "Unknown Role"))
            location   = str(job.get("location", "") or "")
            url        = str(job.get("source_url", "") or "")
            sal_min    = job.get("salary_min") or 0
            sal_max    = job.get("salary_max") or 0
            matched_sk = job.get("matched_skills") or []
            missing_sk = (job.get("missing_skills") or [])[:4]
            reason     = str(job.get("match_reason") or "")
            action     = str(job.get("next_action") or "")

            color       = _COLORS[abs(hash(company)) % len(_COLORS)]
            score_color = "#10b981" if job_score >= 70 else ("#f59e0b" if job_score >= 50 else "#6366f1")

            salary_str = (
                f"${int(sal_min) // 1000}k – ${int(sal_max) // 1000}k"
                if sal_min and sal_max else
                f"From ${int(sal_min) // 1000}k" if sal_min else
                f"Up to ${int(sal_max) // 1000}k" if sal_max else
                "Salary not disclosed"
            )

            matched_pills = " ".join(
                f'<span style="font-size:11px;font-weight:600;color:#10b981;'
                f'background:rgba(16,185,129,0.1);border:1px solid rgba(16,185,129,0.25);'
                f'border-radius:20px;padding:2px 8px;">{s}</span>'
                for s in matched_sk[:5]
            )
            missing_pills = " ".join(
                f'<span style="font-size:11px;font-weight:600;color:#ef4444;'
                f'background:rgba(239,68,68,0.08);border:1px solid rgba(239,68,68,0.2);'
                f'border-radius:20px;padding:2px 8px;">{s}</span>'
                for s in missing_sk
            )
            apply_html = (
                f'<a href="{url}" target="_blank" '
                f'style="display:inline-block;padding:6px 16px;'
                f'background:rgba(99,102,241,0.12);border:1px solid rgba(99,102,241,0.3);'
                f'border-radius:6px;color:#a5b4fc;font-size:12px;font-weight:600;'
                f'text-decoration:none;margin-top:10px;">Apply Now →</a>'
                if url else ""
            )

            st.markdown(
                f'<div style="background:#0d1117;border:1px solid #21262d;'
                f'border-left:4px solid {score_color};border-radius:12px;'
                f'padding:18px 20px;margin-bottom:12px;">'
                f'<div style="display:flex;gap:14px;align-items:flex-start;">'
                f'<div style="width:44px;height:44px;border-radius:10px;flex-shrink:0;'
                f'background:{color};display:flex;align-items:center;justify-content:center;'
                f'font-size:18px;font-weight:800;color:white;">'
                f'{company[0].upper()}</div>'
                f'<div style="flex:1;min-width:0;">'
                f'<div style="display:flex;justify-content:space-between;align-items:flex-start;">'
                f'<div>'
                f'<div style="font-size:15px;font-weight:600;color:#e6edf3;">{title}</div>'
                f'<div style="font-size:12px;color:#8b949e;">{company}'
                f'{" · " + location if location else ""}</div>'
                f'</div>'
                f'<div style="text-align:right;flex-shrink:0;margin-left:12px;">'
                f'<div style="font-size:22px;font-weight:800;color:{score_color};'
                f'letter-spacing:-1px;">{job_score}%</div>'
                f'<div style="font-size:10px;color:#484f58;">match</div>'
                f'</div>'
                f'</div>'
                f'<div style="font-size:14px;font-weight:600;color:#10b981;margin:8px 0;">'
                f'{salary_str}</div>'
                + (
                    f'<div style="margin-bottom:6px;"><span style="font-size:11px;color:#484f58;">You have: </span>'
                    f'{matched_pills}</div>' if matched_pills else ""
                )
                + (
                    f'<div style="margin-bottom:6px;"><span style="font-size:11px;color:#484f58;">Missing: </span>'
                    f'{missing_pills}</div>' if missing_pills else
                    '<div style="font-size:11px;color:#10b981;margin-bottom:6px;">Nothing critical missing</div>'
                )
                + (
                    f'<div style="font-size:11px;color:#6b7280;margin-bottom:4px;">{reason}</div>'
                    if reason else ""
                )
                + (
                    f'<div style="font-size:11px;font-weight:600;color:#6366f1;">{action}</div>'
                    if action else ""
                )
                + apply_html
                + f'</div></div></div>',
                unsafe_allow_html=True,
            )

    # ── 30-day action plan ──────────────────────────────────────────────────────
    st.markdown("<br>", unsafe_allow_html=True)
    st.markdown(
        section_header("Your 30-Day Action Plan", "A concrete learning sprint to close your top gaps"),
        unsafe_allow_html=True,
    )

    top3_gaps = gaps[:3]
    week_plans = [
        ("Week 1–2", top3_gaps[0] if len(top3_gaps) > 0 else None),
        ("Week 2–3", top3_gaps[1] if len(top3_gaps) > 1 else None),
        ("Week 3–4", top3_gaps[2] if len(top3_gaps) > 2 else None),
        ("Week 4",   None),   # apply week
    ]

    cols = st.columns(4)
    for i, (week, skill) in enumerate(week_plans):
        with cols[i]:
            if skill:
                skill_name = skill["name"]
                search_url = (
                    f"https://google.com/search?q=learn+"
                    f"{quote_plus(skill_name)}+free+tutorial+2026"
                )
                st.markdown(
                    f'<div style="background:#0d1117;border:1px solid #21262d;'
                    f'border-radius:12px;padding:16px;min-height:150px;">'
                    f'<div style="font-size:10px;color:#6366f1;font-weight:700;'
                    f'text-transform:uppercase;letter-spacing:0.05em;margin-bottom:6px;">'
                    f'{week}</div>'
                    f'<div style="font-size:15px;font-weight:700;color:#e6edf3;margin-bottom:6px;">'
                    f'{skill_name}</div>'
                    f'<div style="font-size:11px;color:#8b949e;margin-bottom:12px;">'
                    f'In {skill.get("pct", 0)}% of {role_label} jobs</div>'
                    f'<a href="{search_url}" target="_blank" '
                    f'style="font-size:11px;color:#6366f1;text-decoration:none;'
                    f'border:1px solid rgba(99,102,241,0.3);border-radius:6px;'
                    f'padding:4px 10px;">Find resources →</a>'
                    f'</div>',
                    unsafe_allow_html=True,
                )
            else:
                st.markdown(
                    f'<div style="background:#0d1117;border:1px solid rgba(16,185,129,0.3);'
                    f'border-radius:12px;padding:16px;min-height:150px;">'
                    f'<div style="font-size:10px;color:#10b981;font-weight:700;'
                    f'text-transform:uppercase;letter-spacing:0.05em;margin-bottom:6px;">'
                    f'{week}</div>'
                    f'<div style="font-size:22px;margin-bottom:6px;">🚀</div>'
                    f'<div style="font-size:15px;font-weight:700;color:#e6edf3;margin-bottom:6px;">'
                    f'Apply!</div>'
                    f'<div style="font-size:11px;color:#8b949e;">'
                    f'Use your top matches above and start applying</div>'
                    f'</div>',
                    unsafe_allow_html=True,
                )

    # ── Reset ───────────────────────────────────────────────────────────────────
    st.markdown("<br>", unsafe_allow_html=True)
    col1, col2 = st.columns([1, 3])
    with col1:
        if st.button("← Start Over", use_container_width=True, key="step3_reset"):
            for key in [
                "ci_step", "ci_cv", "ci_profile", "ci_skills",
                "ci_matched", "ci_gaps", "ci_score",
                "ci_role", "ci_role_label", "ci_seniority", "ci_salary",
            ]:
                st.session_state.pop(key, None)
            st.rerun()
    with col2:
        if st.button("← Edit Profile", use_container_width=True, key="step3_back"):
            st.session_state["ci_step"] = 1
            st.rerun()


# ── Entry point ────────────────────────────────────────────────────────────────

def render() -> None:
    try:
        _render_inner()
    except Exception as exc:
        st.error("Career Intelligence failed to load. Please refresh.")
        with st.expander("Technical details"):
            st.code(str(exc))
        if st.button("Retry"):
            st.rerun()


def _render_inner() -> None:
    page_header(
        "My Targeting Brief",
        "Paste your CV — find out which skills to build next and which jobs to apply for, based on live market data.",
        "🎯",
    )

    if "ci_step" not in st.session_state:
        st.session_state["ci_step"] = 1

    step = st.session_state["ci_step"]

    if step == 1:
        _step1()
    elif step == 2:
        _step2()
    else:
        _step3()
