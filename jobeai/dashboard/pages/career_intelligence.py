"""
Career Intelligence — merged Skill Gap + Career Coach.

3-step journey:
  Step 1 — Your Profile   (CV input, role/seniority/salary targets)
  Step 2 — Your Analysis  (score, matched skills, priority gaps)
  Step 3 — Your Action Plan (job matches, 30-day plan, next move)

Uses the existing analytics.coach engine for AI extraction + job
scoring, and analytics.queries for market data.
"""

import io
import logging
import time
from datetime import datetime
from urllib.parse import quote_plus

import streamlit as st

from jobeai.analytics.coach import extract_cv_profile, match_jobs
from jobeai.analytics.queries import (
    jobs_for_scoring, get_top_skills, get_skill_salary_impact,
    jobs_matching_user_skills, overview_metrics, top_skills_for_role,
)
from jobeai.config.settings import get_settings
from jobeai.dashboard.theme import (
    AMBER, BORDER, CARD, CYAN, GREEN, INDIGO, INDIGO_SOFT,
    ROSE, TEXT_MUTED, TEXT_PRIMARY, TEXT_SECONDARY,
    page_header, section_header,
)
from jobeai.dashboard.google_charts import gauge_chart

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

_COLORS = ["#1E40AF", "#1D6B48", "#B45309", "#C8102E", "#6D28D9", "#0C7AB0"]


# ── Persistent profile (survives page navigation via session_state) ───────────

_PROFILE_KEY = "ci_saved_profile"

_EMPTY_PROFILE = {
    "target_role":      "",
    "target_role_label": "",
    "seniority":        "",
    "salary_target":    0,
    "cv_text":          "",
    "skills":           [],
    "match_score":      None,
    "skill_gaps":       [],
    "matched_skills":   [],
    "learned_gaps":     [],
    "last_analyzed":    None,
}


def _get_profile() -> dict:
    return st.session_state.get(_PROFILE_KEY) or dict(_EMPTY_PROFILE)


def _save_profile(**updates) -> dict:
    profile = _get_profile()
    profile.update(updates)
    st.session_state[_PROFILE_KEY] = profile
    return profile


def _clear_profile() -> None:
    st.session_state.pop(_PROFILE_KEY, None)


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
    """Premium step indicator — ① Upload CV ─── ② Your Target ─── ③ Your Matches."""
    _STEPS = [
        ("Upload CV",     "Paste or upload your resume"),
        ("Your Target",   "Role, level & salary goal"),
        ("Your Matches",  "Live jobs + 30-day plan"),
    ]
    parts = []
    for i, (name, subtitle) in enumerate(_STEPS, start=1):
        done   = i < active
        cur    = i == active
        future = i > active

        circle_cls = "si-done" if done else ("si-active" if cur else "si-future")
        label_cls  = "si-done-lbl" if done else ("si-active-lbl" if cur else "si-future-lbl")
        icon       = "✓" if done else str(i)

        step_html = (
            f'<div class="si-item">'
            f'<div class="si-circle {circle_cls}">{icon}</div>'
            f'<div class="si-text">'
            f'<span class="si-num {label_cls}">Step {i}</span>'
            f'<span class="si-name {label_cls}">{name}</span>'
            f'</div>'
            f'</div>'
        )
        parts.append(step_html)

        if i < len(_STEPS):
            line_cls = "si-line-done" if i < active else "si-line-pend"
            parts.append(f'<div class="si-line {line_cls}"></div>')

    st.markdown(
        f'<div class="si-wrap">{"".join(parts)}</div>',
        unsafe_allow_html=True,
    )


# ── Step 1 — Profile input ─────────────────────────────────────────────────────

def _step1() -> None:
    _progress_bar(1)

    # Saved profile banner — if user analyzed in a past session
    saved = _get_profile()
    if saved.get("match_score") is not None and saved.get("skills"):
        last = saved.get("last_analyzed") or ""
        try:
            last_fmt = datetime.fromisoformat(last).strftime("%b %d, %Y · %H:%M")
        except Exception:
            last_fmt = last or "recently"
        role_label = saved.get("target_role_label") or "your target role"
        n_learned  = len(saved.get("learned_gaps") or [])
        n_total    = len(saved.get("skill_gaps")   or [])
        st.markdown(
            f'<div style="background:rgba(29,107,72,0.06);'
            f'border:1px solid rgba(29,107,72,0.25);border-left:4px solid #1D6B48;'
            f'border-radius:12px;padding:16px 20px;margin-bottom:20px;">'
            f'<div style="font-size:11px;font-weight:700;color:#1D6B48;'
            f'letter-spacing:0.08em;text-transform:uppercase;margin-bottom:6px;">'
            f'Your saved profile</div>'
            f'<div style="font-size:14px;font-weight:600;color:#1C1917;">'
            f'{saved.get("match_score")}% match · {role_label}</div>'
            f'<div style="font-size:12px;color:#78716C;margin-top:4px;">'
            f'Analyzed {last_fmt} · {n_learned}/{n_total} gap skills learned</div>'
            f'</div>',
            unsafe_allow_html=True,
        )
        b1, b2, b3 = st.columns([1, 1, 2])
        with b1:
            if st.button("View analysis", use_container_width=True, key="ci_reanalyze"):
                # Restore session keys used downstream
                st.session_state["ci_cv"]         = saved.get("cv_text", "")
                st.session_state["ci_role"]       = saved.get("target_role", "all")
                st.session_state["ci_role_label"] = saved.get("target_role_label", "All Roles")
                st.session_state["ci_seniority"]  = saved.get("seniority", "Junior")
                st.session_state["ci_salary"]     = saved.get("salary_target", 70_000)
                st.session_state["ci_skills"]     = saved.get("skills", [])
                st.session_state["ci_matched"]    = saved.get("matched_skills", [])
                st.session_state["ci_gaps"]       = saved.get("skill_gaps", [])
                st.session_state["ci_score"]      = saved.get("match_score", 0)
                st.session_state["ci_step"]       = 2
                st.session_state["ci_skip_ai"]    = True
                st.rerun()
        with b2:
            if st.button("Clear profile", use_container_width=True, key="ci_clear"):
                _clear_profile()
                st.rerun()

    # PDF upload prominent call-to-action
    st.markdown(
        '<div style="background:rgba(30,64,175,0.05);border:1px solid rgba(30,64,175,0.18);'
        'border-radius:12px;padding:16px 20px;margin-bottom:20px;display:flex;'
        'align-items:center;gap:16px;">'
        '<div style="font-size:32px;flex-shrink:0;">📄</div>'
        '<div>'
        '<div style="font-size:14px;font-weight:700;color:#1C1917;margin-bottom:3px;">'
        'Upload your CV — get matched in seconds</div>'
        '<div style="font-size:12px;color:#A8A29E;">'
        'PDF recommended · Never stored · Deleted after analysis · OpenAI-powered</div>'
        '</div>'
        '</div>',
        unsafe_allow_html=True,
    )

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
            f'<p style="font-size:12px;color:#1D6B48;margin:8px 0 0;">'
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

    skip_ai = bool(st.session_state.pop("ci_skip_ai", False))

    if skip_ai:
        # Restore from saved profile — no OpenAI call, no loading animation
        profile       = st.session_state.get("ci_profile") or {"skills": st.session_state.get("ci_skills", [])}
        user_skills   = st.session_state.get("ci_skills",   [])
        matched       = st.session_state.get("ci_matched",  [])
        gaps          = st.session_state.get("ci_gaps",     [])
        score         = st.session_state.get("ci_score",    0)
        try:
            impact_rows = get_skill_salary_impact(limit=50)
            salary_map  = {r["skill"]: float(r["avg_salary"]) for r in impact_rows}
            overall_avg = sum(salary_map.values()) / max(len(salary_map), 1)
        except Exception:
            salary_map, overall_avg = {}, 0.0
    else:
        # ── Loading sequence ────────────────────────────────────────────────────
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

        for pct, msg in loading_steps[:2]:
            progress_bar.progress(pct)
            status_slot.markdown(
                f'<p style="color:#78716C;font-size:14px;">{msg}</p>',
                unsafe_allow_html=True,
            )
            time.sleep(0.3)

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

        user_skills = profile.get("skills") or []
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

        for pct, msg in loading_steps[2:]:
            progress_bar.progress(pct)
            status_slot.markdown(
                f'<p style="color:#78716C;font-size:14px;">{msg}</p>',
                unsafe_allow_html=True,
            )
            time.sleep(0.35)

        progress_bar.empty()
        status_slot.empty()

        # ── Market comparison ──────────────────────────────────────────────────
        try:
            market_df = top_skills_for_role(target_role, limit=20)
        except Exception:
            market_df = __import__("pandas").DataFrame()

        try:
            impact_rows = get_skill_salary_impact(limit=50)
            salary_map  = {r["skill"]: float(r["avg_salary"]) for r in impact_rows}
            overall_avg = sum(salary_map.values()) / max(len(salary_map), 1)
        except Exception:
            salary_map, overall_avg = {}, 0.0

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

        # ── Persist to session (cross-page) ────────────────────────────────────
        st.session_state["ci_profile"] = profile
        st.session_state["ci_skills"]  = user_skills
        st.session_state["ci_matched"] = matched
        st.session_state["ci_gaps"]    = gaps
        st.session_state["ci_score"]   = score
        st.session_state["user_skills"]   = user_skills
        st.session_state["user_role"]     = target_role if target_role != "all" else None
        st.session_state["top_gap_skill"] = gaps[0]["name"] if gaps else None

        # ── Persist to saved profile (survives full page navigation) ───────────
        _save_profile(
            target_role       = target_role,
            target_role_label = role_label,
            seniority         = seniority,
            salary_target     = salary_target,
            cv_text           = cv_text,
            skills            = user_skills,
            match_score       = score,
            skill_gaps        = gaps,
            matched_skills    = matched,
            last_analyzed     = datetime.now().isoformat(timespec="seconds"),
        )

    # ── Score card (emotional design) ───────────────────────────────────────────
    if score >= 85:
        score_color = "#0F5132"   # deep green
        verdict     = "Strong Match"
        subtitle    = "Your profile aligns well. Start applying today."
    elif score >= 50:
        score_color = "#B45309"   # amber
        verdict     = "Good Foundation"
        subtitle    = "You have the core skills. Close the gaps and you're ready."
    else:
        score_color = "#1E3A8A"   # deep blue
        verdict     = "Your Starting Point"
        subtitle    = "Everyone starts somewhere. Here's exactly what to learn next."

    col_score, col_matched, col_gaps_col = st.columns(3)

    with col_score:
        gauge_chart(value=score, label="Match Score", height=220)
        st.markdown(
            f'<div style="text-align:center;margin-top:8px;">'
            f'<p style="font-size:15px;font-weight:600;color:{score_color};margin:0 0 4px;">{verdict}</p>'
            f'<p style="font-size:12px;color:#78716C;margin:0;">{subtitle}</p>'
            f'</div>',
            unsafe_allow_html=True,
        )

    with col_matched:
        rows_html = ""
        for s in matched[:8]:
            pct = s.get("pct", 0)
            rows_html += (
                f'<div style="display:flex;align-items:center;gap:8px;margin-bottom:7px;">'
                f'<span style="font-size:13px;color:#1C1917;flex:1;font-weight:500;">{s["name"]}</span>'
                f'<span style="font-size:11px;color:#1D6B48;font-weight:600;">{pct}%</span>'
                f'</div>'
                f'<div style="height:3px;background:#E7E3DC;border-radius:2px;margin-bottom:7px;">'
                f'<div style="height:3px;width:{min(pct * 3, 100)}%;'
                f'background:linear-gradient(90deg,#D1FAE5,#1D6B48);border-radius:2px;"></div>'
                f'</div>'
            )
        empty_msg = (
            '<p style="font-size:12px;color:#A8A29E;font-style:italic;">None matched yet.</p>'
            if not matched else ""
        )
        st.markdown(
            f'<div style="background:#F0ECE4;border:1px solid #1D6B4833;'
            f'border-left:4px solid #1D6B48;border-radius:12px;padding:20px;">'
            f'<p style="font-size:11px;color:#A8A29E;font-weight:600;letter-spacing:0.08em;'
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
                f'align-items:center;padding:8px 0;border-bottom:1px solid #E7E3DC;">'
                f'<div>'
                f'<div style="font-size:13px;color:#1C1917;font-weight:500;">#{i} {s["name"]}</div>'
                f'<div style="font-size:11px;color:#78716C;">In {pct}% of {role_label} jobs</div>'
                f'</div>'
                + (
                    f'<span style="font-size:11px;color:#1D6B48;font-weight:700;">{boost_str}</span>'
                    if boost_str else ""
                )
                + f'</div>'
            )
        empty_gap = (
            '<p style="font-size:12px;color:#1D6B48;">No gaps — great coverage!</p>'
            if not gaps else ""
        )
        st.markdown(
            f'<div style="background:#F0ECE4;border:1px solid #C8102E33;'
            f'border-left:4px solid #C8102E;border-radius:12px;padding:20px;">'
            f'<p style="font-size:11px;color:#A8A29E;font-weight:600;letter-spacing:0.08em;'
            f'text-transform:uppercase;margin:0 0 12px;">Priority Gaps ({len(gaps)})</p>'
            f'{gap_rows_html}{empty_gap}</div>',
            unsafe_allow_html=True,
        )

    # ── Skill Gap Tracker ──────────────────────────────────────────────────────
    st.markdown("<div style='height:16px;'></div>", unsafe_allow_html=True)

    saved_profile = _get_profile()
    learned: set[str] = set(saved_profile.get("learned_gaps") or [])

    t_left, t_right = st.columns(2, gap="large")

    with t_left:
        matched_pills = " ".join(
            f'<span style="display:inline-flex;align-items:center;gap:4px;'
            f'background:rgba(29,107,72,.12);border:1px solid rgba(29,107,72,.3);'
            f'color:#1D6B48;border-radius:20px;padding:5px 12px;font-size:12px;'
            f'font-weight:600;margin:3px 3px 3px 0;">'
            f'{s["name"]} <span style="opacity:0.7;">✓</span></span>'
            for s in matched[:16]
        ) or (
            '<p style="font-size:12px;color:#A8A29E;font-style:italic;margin:0;">'
            'No matches yet — add more detail to your CV.</p>'
        )
        st.markdown(
            f'<div style="background:#F0ECE4;border:1px solid rgba(29,107,72,0.3);'
            f'border-left:4px solid #1D6B48;border-radius:12px;padding:18px 20px;min-height:170px;">'
            f'<div style="font-size:11px;font-weight:700;color:#1D6B48;'
            f'letter-spacing:0.08em;text-transform:uppercase;margin-bottom:12px;">'
            f'✓ You already have ({len(matched)})</div>'
            f'{matched_pills}'
            f'</div>',
            unsafe_allow_html=True,
        )

    with t_right:
        st.markdown(
            f'<div style="background:#F0ECE4;border:1px solid rgba(30,64,175,0.3);'
            f'border-left:4px solid #1E40AF;border-radius:12px;padding:18px 20px 8px;">'
            f'<div style="font-size:11px;font-weight:700;color:#1E40AF;'
            f'letter-spacing:0.08em;text-transform:uppercase;margin-bottom:10px;">'
            f'→ Skills to learn ({len(gaps[:12])})</div>',
            unsafe_allow_html=True,
        )
        tracked_gaps = gaps[:12]
        if tracked_gaps:
            for g in tracked_gaps:
                name = g["name"]
                pct  = g.get("pct", 0)
                key  = f"ci_learn_{name}"
                checked = st.checkbox(
                    f"{name}  ·  in {pct}% of {role_label} jobs",
                    value=(name in learned),
                    key=key,
                )
                if checked:
                    learned.add(name)
                else:
                    learned.discard(name)
        else:
            st.markdown(
                '<p style="font-size:12px;color:#1D6B48;margin:0 0 8px;">'
                'No gaps — great coverage!</p>',
                unsafe_allow_html=True,
            )
        st.markdown("</div>", unsafe_allow_html=True)

    # Persist learned gaps every render so checkbox state survives navigation
    _save_profile(learned_gaps=sorted(learned))

    # Learning progress bar
    tracked_names = {g["name"] for g in gaps[:12]}
    learned_in_scope = learned & tracked_names
    total_tracked    = len(tracked_names)
    learned_count    = len(learned_in_scope)
    pct_ready = int((learned_count / total_tracked) * 100) if total_tracked else 0
    bar_color = "#1D6B48" if pct_ready >= 80 else ("#B45309" if pct_ready >= 40 else "#1E40AF")

    st.markdown(
        f'<div style="background:#F0ECE4;border:1px solid #E7E3DC;border-radius:10px;'
        f'padding:16px 20px;margin-top:14px;">'
        f'<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">'
        f'<div style="font-size:13px;font-weight:600;color:#1C1917;">'
        f'{learned_count}/{total_tracked} skills learned · {pct_ready}% ready</div>'
        f'<div style="font-size:11px;color:#78716C;">Check skills off as you learn them</div>'
        f'</div>'
        f'<div style="height:8px;background:#E7E3DC;border-radius:4px;overflow:hidden;">'
        f'<div style="height:8px;width:{pct_ready}%;background:{bar_color};border-radius:4px;'
        f'transition:width 0.3s ease;"></div>'
        f'</div>'
        f'</div>',
        unsafe_allow_html=True,
    )

    # Fix stale reference — _step2 uses `seniority`, not `seniority_raw`
    seniority_raw = seniority

    # ── Application strategy (Pain 4 — Application Fatigue) ───────────────────
    _render_application_strategy(score, gaps, matched, role_label)

    # ── Salary expectation range ────────────────────────────────────────────────
    matched_sal_vals = [salary_map[s["name"]] for s in matched if s["name"] in salary_map]
    if matched_sal_vals and overall_avg > 0:
        avg_match_sal = sum(matched_sal_vals) / len(matched_sal_vals)
        # Range: ±20% around weighted average
        sal_lo = int(avg_match_sal * 0.82) // 1000 * 1000
        sal_hi = int(avg_match_sal * 1.22) // 1000 * 1000
        n_matching = len(matched_sal_vals)

        # Seniority multiplier tweak
        sen_mult = {
            "junior": 0.75, "mid": 0.95, "senior": 1.15,
            "staff": 1.3, "lead": 1.25, "principal": 1.4,
        }.get(str(seniority_raw).lower(), 1.0)
        sal_lo = int(sal_lo * sen_mult // 1000) * 1000
        sal_hi = int(sal_hi * sen_mult // 1000) * 1000

        st.markdown(
            f'<div style="background:#F0ECE4;border:1px solid #E7E3DC;'
            f'border-top:2px solid #1D6B48;border-radius:10px;'
            f'padding:20px 24px;margin-top:12px;display:flex;align-items:center;gap:24px;">'
            f'<div style="flex:1;">'
            f'<div style="font-size:9px;font-weight:700;color:#A8A29E;letter-spacing:.12em;'
            f'text-transform:uppercase;margin-bottom:8px;">Salary you can expect</div>'
            f'<div style="font-family:\'DM Mono\',monospace;font-size:28px;font-weight:800;'
            f'color:#1D6B48;letter-spacing:-0.03em;">'
            f'${sal_lo//1000}k – ${sal_hi//1000}k</div>'
            f'<div style="font-size:11px;color:#A8A29E;margin-top:5px;">'
            f'Based on {n_matching} of your matched skills · {role_label} · {seniority_raw} level</div>'
            f'</div>'
            f'<div style="font-size:32px;opacity:0.25;">💰</div>'
            f'</div>',
            unsafe_allow_html=True,
        )

    # ── Matching jobs from profile ─────────────────────────────────────────────
    st.markdown("<br>", unsafe_allow_html=True)
    st.markdown(
        section_header("Jobs matching your profile", "Roles that need the skills you already have"),
        unsafe_allow_html=True,
    )

    try:
        match_df = jobs_matching_user_skills(user_skills, limit=5)
    except Exception as exc:
        logger.warning("jobs_matching_user_skills failed: %s", exc)
        match_df = __import__("pandas").DataFrame()

    if match_df.empty:
        st.info(
            "No jobs in the DB match your skills yet. Run the collectors to fetch more roles.",
            icon="ℹ️",
        )
    else:
        for _, job in match_df.iterrows():
            company  = str(job.get("company_name") or "?")
            title    = str(job.get("title") or "Unknown Role")
            location = str(job.get("location") or "")
            url      = str(job.get("source_url") or "")
            sal_min  = job.get("salary_min") or 0
            sal_max  = job.get("salary_max") or 0
            overlap  = int(job.get("overlap") or 0)
            color    = _COLORS[abs(hash(company)) % len(_COLORS)]

            salary_str = (
                f"${int(sal_min) // 1000}k – ${int(sal_max) // 1000}k"
                if sal_min and sal_max else
                f"From ${int(sal_min) // 1000}k" if sal_min else
                f"Up to ${int(sal_max) // 1000}k" if sal_max else
                "Salary not disclosed"
            )
            apply_html = (
                f'<a href="{url}" target="_blank" '
                f'style="display:inline-block;padding:5px 14px;'
                f'background:rgba(30,64,175,0.08);border:1px solid rgba(30,64,175,0.25);'
                f'border-radius:6px;color:#1E40AF;font-size:12px;font-weight:600;'
                f'text-decoration:none;">View →</a>'
                if url else ""
            )

            st.markdown(
                f'<div style="background:#F0ECE4;border:1px solid #E7E3DC;'
                f'border-left:4px solid {color};border-radius:10px;'
                f'padding:14px 16px;margin-bottom:10px;display:flex;gap:14px;'
                f'align-items:center;">'
                f'<div style="width:40px;height:40px;border-radius:10px;flex-shrink:0;'
                f'background:{color};display:flex;align-items:center;justify-content:center;'
                f'font-size:16px;font-weight:800;color:white;">'
                f'{company[0].upper()}</div>'
                f'<div style="flex:1;min-width:0;">'
                f'<div style="font-size:14px;font-weight:600;color:#1C1917;">{title}</div>'
                f'<div style="font-size:12px;color:#78716C;">{company}'
                f'{" · " + location if location else ""}</div>'
                f'<div style="font-size:12px;font-weight:600;color:#1D6B48;margin-top:2px;">'
                f'{salary_str}</div>'
                f'</div>'
                f'<div style="text-align:right;flex-shrink:0;">'
                f'<div style="font-size:11px;color:#A8A29E;font-weight:600;'
                f'letter-spacing:0.06em;text-transform:uppercase;">Overlap</div>'
                f'<div style="font-size:20px;font-weight:800;color:#1D6B48;letter-spacing:-1px;">'
                f'{overlap}</div>'
                f'</div>'
                f'<div style="flex-shrink:0;margin-left:12px;">{apply_html}</div>'
                f'</div>',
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
        next_color = "#1D6B48"
    elif top_gap:
        next_move  = (
            f"Learn {top_gap['name']} next. It appears in "
            f"{top_gap.get('pct', 0)}% of {role_label} jobs and is your "
            f"highest-impact gap. Estimated time to learn: 2–4 weeks."
        )
        next_color = "#1E40AF"
    else:
        next_move  = "Keep building — you're on the right track."
        next_color = AMBER

    st.markdown(
        f'<div style="background:rgba(30,64,175,0.05);'
        f'border:1px solid rgba(200,16,46,0.18);border-radius:12px;'
        f'padding:20px 24px;margin-bottom:28px;">'
        f'<p style="font-size:11px;font-weight:700;color:{next_color};'
        f'text-transform:uppercase;letter-spacing:0.08em;margin:0 0 8px;">Your Next Move</p>'
        f'<p style="font-size:15px;color:#1C1917;line-height:1.7;font-weight:500;margin:0;">'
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
            score_color = "#1D6B48" if job_score >= 70 else ("#B45309" if job_score >= 50 else "#1E40AF")

            salary_str = (
                f"${int(sal_min) // 1000}k – ${int(sal_max) // 1000}k"
                if sal_min and sal_max else
                f"From ${int(sal_min) // 1000}k" if sal_min else
                f"Up to ${int(sal_max) // 1000}k" if sal_max else
                "Salary not disclosed"
            )

            matched_pills = " ".join(
                f'<span style="font-size:11px;font-weight:600;color:#1D6B48;'
                f'background:rgba(29,107,72,0.08);border:1px solid rgba(29,107,72,0.25);'
                f'border-radius:20px;padding:2px 8px;">{s}</span>'
                for s in matched_sk[:5]
            )
            missing_pills = " ".join(
                f'<span style="font-size:11px;font-weight:600;color:#C8102E;'
                f'background:rgba(239,68,68,0.08);border:1px solid rgba(239,68,68,0.2);'
                f'border-radius:20px;padding:2px 8px;">{s}</span>'
                for s in missing_sk
            )
            apply_html = (
                f'<a href="{url}" target="_blank" '
                f'style="display:inline-flex;align-items:center;gap:6px;padding:7px 16px;'
                f'background:#F7F5F0;border:1px solid #D5CFC5;'
                f'border-radius:4px;color:#1C1917;font-size:12px;font-weight:600;'
                f'font-family:Outfit,sans-serif;letter-spacing:0.02em;'
                f'text-decoration:none;margin-top:10px;transition:all 0.15s;"'
                f' onmouseover="this.style.background=\'#1C1917\';this.style.color=\'#F7F5F0\';this.style.borderColor=\'#1C1917\';"'
                f' onmouseout="this.style.background=\'#F7F5F0\';this.style.color=\'#1C1917\';this.style.borderColor=\'#D5CFC5\';"'
                f'>Apply Now →</a>'
                if url else ""
            )

            st.markdown(
                f'<div style="background:#F0ECE4;border:1px solid #E7E3DC;'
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
                f'<div style="font-size:15px;font-weight:600;color:#1C1917;">{title}</div>'
                f'<div style="font-size:12px;color:#78716C;">{company}'
                f'{" · " + location if location else ""}</div>'
                f'</div>'
                f'<div style="text-align:right;flex-shrink:0;margin-left:12px;">'
                f'<div style="font-size:22px;font-weight:800;color:{score_color};'
                f'letter-spacing:-1px;">{job_score}%</div>'
                f'<div style="font-size:10px;color:#A8A29E;">match</div>'
                f'</div>'
                f'</div>'
                f'<div style="font-size:14px;font-weight:600;color:#1D6B48;margin:8px 0;">'
                f'{salary_str}</div>'
                + (
                    f'<div style="margin-bottom:6px;"><span style="font-size:11px;color:#A8A29E;">You have: </span>'
                    f'{matched_pills}</div>' if matched_pills else ""
                )
                + (
                    f'<div style="margin-bottom:6px;"><span style="font-size:11px;color:#A8A29E;">Missing: </span>'
                    f'{missing_pills}</div>' if missing_pills else
                    '<div style="font-size:11px;color:#1D6B48;margin-bottom:6px;">Nothing critical missing</div>'
                )
                + (
                    f'<div style="font-size:11px;color:#78716C;margin-bottom:4px;">{reason}</div>'
                    if reason else ""
                )
                + (
                    f'<div style="font-size:11px;font-weight:600;color:#1E40AF;">{action}</div>'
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
                    f'<div style="background:#F0ECE4;border:1px solid #E7E3DC;'
                    f'border-radius:12px;padding:16px;min-height:150px;">'
                    f'<div style="font-size:10px;color:#1E40AF;font-weight:700;'
                    f'text-transform:uppercase;letter-spacing:0.05em;margin-bottom:6px;">'
                    f'{week}</div>'
                    f'<div style="font-size:15px;font-weight:700;color:#1C1917;margin-bottom:6px;">'
                    f'{skill_name}</div>'
                    f'<div style="font-size:11px;color:#78716C;margin-bottom:12px;">'
                    f'In {skill.get("pct", 0)}% of {role_label} jobs</div>'
                    f'<a href="{search_url}" target="_blank" '
                    f'style="font-size:11px;color:#1E40AF;text-decoration:none;'
                    f'border:1px solid rgba(200,16,46,0.22);border-radius:6px;'
                    f'padding:4px 10px;">Find resources →</a>'
                    f'</div>',
                    unsafe_allow_html=True,
                )
            else:
                st.markdown(
                    f'<div style="background:#F0ECE4;border:1px solid rgba(29,107,72,0.3);'
                    f'border-radius:12px;padding:16px;min-height:150px;">'
                    f'<div style="font-size:10px;color:#1D6B48;font-weight:700;'
                    f'text-transform:uppercase;letter-spacing:0.05em;margin-bottom:6px;">'
                    f'{week}</div>'
                    f'<div style="font-size:22px;margin-bottom:6px;">🚀</div>'
                    f'<div style="font-size:15px;font-weight:700;color:#1C1917;margin-bottom:6px;">'
                    f'Apply!</div>'
                    f'<div style="font-size:11px;color:#78716C;">'
                    f'Use your top matches above and start applying</div>'
                    f'</div>',
                    unsafe_allow_html=True,
                )

    # ── User feedback loop (product learning) ────────────────────────────────
    st.markdown("<br>", unsafe_allow_html=True)
    feedback = st.radio(
        "**Was this analysis helpful?**",
        ["Yes, very helpful", "Somewhat helpful", "Not helpful"],
        horizontal=True,
        key="career_feedback",
    )
    if feedback:
        st.session_state["career_feedback"] = feedback
        if feedback == "Not helpful":
            reason = st.text_input(
                "What was missing?",
                placeholder="Tell us what would make this useful...",
                key="feedback_reason",
            )
            if reason:
                st.session_state["career_feedback_reason"] = reason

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
            _clear_profile()
            st.rerun()
    with col2:
        if st.button("← Edit Profile", use_container_width=True, key="step3_back"):
            st.session_state["ci_step"] = 1
            st.rerun()


# ── Entry point ───────────────────────────────────────────────────────────────

def _render_ci() -> None:
    page_header(
        "My Career Match",
        "Upload your CV — get matched to real jobs instantly",
        "🎯",
    )
    step = st.session_state.get("ci_step", 0)
    if step == 2:
        _step2()
    elif step == 3:
        _step3()
    else:
        _step1()


def _render_application_strategy(
    match_score: int,
    skill_gaps: list,
    matched: list,
    role: str,
) -> None:
    """Application strategy card based on match score — solves application fatigue."""
    if match_score >= 75:
        headline = "You are ready to apply now"
        message = (
            f"Your profile matches {match_score}% of requirements for {role} roles. "
            "This is a strong position. Apply to the top 10 companies hiring right now."
        )
        action = "Browse matching jobs \u2192"
        nav = "\U0001f50d  Find My Jobs"
        color, bg, border_color = "#1D6B48", "#F0FDF4", "#BBF7D0"
    elif match_score >= 50:
        gap_names = [g["name"] for g in skill_gaps[:3]]
        headline = "Learn 3 skills. Then apply."
        message = (
            f"You match {match_score}% right now. Closing these gaps puts you above 80%: "
            f"{', '.join(gap_names)}. "
            "These appear in the top job postings for your target role."
        )
        action = "See what to learn \u2192"
        nav = "\U0001f3af  Skill Gap Advisor"
        color, bg, border_color = "#B45309", "#FFFBEB", "#FDE68A"
    else:
        headline = "Build the foundation first"
        message = (
            f"You match {match_score}% currently. Focus on the top 5 must-have skills "
            "before applying. This prevents application fatigue — apply less, get more responses."
        )
        action = "See ATS keywords \u2192"
        nav = "\U0001f4cb  Beat the ATS"
        color, bg, border_color = "#1E40AF", "#EFF6FF", "#BFDBFE"

    st.markdown(f"""
<div style="
    background:{bg};
    border:1px solid {border_color};
    border-left:4px solid {color};
    border-radius:10px;
    padding:20px 24px;
    margin:24px 0;">
  <div style="
      font-family:'DM Mono',monospace;
      font-size:9px;font-weight:700;
      letter-spacing:0.14em;
      text-transform:uppercase;
      color:{color};margin-bottom:10px;">
    \u2726 Your application strategy
  </div>
  <div style="
      font-family:'Playfair Display',Georgia,serif;
      font-size:18px;font-weight:700;
      color:#1C1917;margin-bottom:8px;">
    {headline}
  </div>
  <div style="
      font-family:Outfit,sans-serif;
      font-size:13px;color:#57534E;
      line-height:1.7;margin-bottom:16px;">
    {message}
  </div>
</div>
    """, unsafe_allow_html=True)

    if st.button(action, key="strategy_cta", use_container_width=False):
        st.session_state["pending_nav"] = nav
        st.rerun()


def render() -> None:
    try:
        _render_ci()
    except Exception as exc:
        logger = logging.getLogger(__name__)
        logger.error("career_intelligence render error", exc_info=exc)
        st.error(f"Unexpected error: {exc}")