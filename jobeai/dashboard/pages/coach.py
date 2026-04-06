"""
AI Career Coach — paste your CV, get matched to real jobs and a personalised action plan.

Flow
----
1. User pastes full CV / resume text
2. GPT-4o-mini extracts: skills, seniority, experience years, role types, summary
3. Match extracted skills against real jobs in the DB → top 3 ranked by skill overlap
4. Compute unlock-gains: "Learn Docker → qualify for 47 more jobs"
5. Display: Profile card | Job matches | Skill gap report | Action plan
"""

import logging
import os
from collections import Counter

import streamlit as st

from jobeai.analytics.coach import compute_unlock_gains, extract_cv_profile, match_jobs
from jobeai.analytics.queries import jobs_for_scoring
from jobeai.config.settings import get_settings
from jobeai.dashboard.theme import (
    AMBER, AMBER_SOFT, BORDER, CARD, CYAN, CYAN_SOFT,
    GREEN, GREEN_SOFT, INDIGO, INDIGO_SOFT,
    ROSE, ROSE_SOFT, TEXT_MUTED, TEXT_PRIMARY, TEXT_SECONDARY,
    page_header, section_header,
)

logger = logging.getLogger(__name__)


def _show_openai_error(exc: Exception) -> None:
    """Show a user-friendly error message based on the OpenAI exception type."""
    try:
        from openai import RateLimitError, AuthenticationError, APIConnectionError
        if isinstance(exc, RateLimitError):
            st.error(
                "OpenAI credits exhausted. Add credits at **platform.openai.com** "
                "and then refresh.",
                icon="❌",
            )
            return
        if isinstance(exc, AuthenticationError):
            st.error(
                "Invalid API key. Check **OPENAI_API_KEY** in your `.env` file.",
                icon="❌",
            )
            return
        if isinstance(exc, APIConnectionError):
            st.error(
                "Could not reach OpenAI. Check your internet connection.",
                icon="❌",
            )
            return
    except ImportError:
        pass
    msg = str(exc).lower()
    if "insufficient_quota" in msg or "quota" in msg:
        st.error(
            "OpenAI credits exhausted. Add credits at **platform.openai.com** "
            "and then refresh.",
            icon="❌",
        )
    elif "invalid_api_key" in msg or "authentication" in msg or "401" in msg:
        st.error(
            "Invalid API key. Check **OPENAI_API_KEY** in your `.env` file.",
            icon="❌",
        )
    else:
        st.error(
            f"Could not reach OpenAI. Check your connection. ({exc})",
            icon="❌",
        )


# ── HTML helpers ───────────────────────────────────────────────────────────────

def _pill(label: str, color: str, bg: str) -> str:
    return (
        f'<span style="display:inline-block;font-size:11px;font-weight:600;'
        f'color:{color};background:{bg};border:1px solid {color}30;'
        f'border-radius:20px;padding:3px 10px;margin:3px 3px;">{label}</span>'
    )


def _match_color(pct: int) -> tuple[str, str]:
    """Return (border_color, bg_color) for a match percentage."""
    if pct >= 70:
        return GREEN, GREEN_SOFT
    if pct >= 40:
        return AMBER, AMBER_SOFT
    if pct >= 20:
        return CYAN, CYAN_SOFT
    return ROSE, ROSE_SOFT


def _job_card(job: dict, rank: int) -> str:
    score = job["score"]          # 0-100 composite
    color, bg = _match_color(score)

    salary = ""
    lo, hi = job.get("salary_min"), job.get("salary_max")
    if lo and hi:
        try:
            salary = f'<span style="color:{GREEN};font-weight:600;"> · ${int(float(lo)):,}–${int(float(hi)):,}</span>'
        except (TypeError, ValueError):
            pass
    elif hi:
        try:
            salary = f'<span style="color:{GREEN};font-weight:600;"> · up to ${int(float(hi)):,}</span>'
        except (TypeError, ValueError):
            pass

    remote_tag = ""
    if job.get("remote_type") and job["remote_type"] not in ("nan", "None", ""):
        remote_tag = (
            f'<span style="font-size:10px;color:{CYAN};background:{CYAN}18;'
            f'border:1px solid {CYAN}30;border-radius:4px;padding:1px 6px;margin-left:6px;">'
            f'{job["remote_type"]}</span>'
        )

    matched_pills = "".join(
        f'<span style="font-size:10px;background:{GREEN_SOFT};color:{GREEN};'
        f'border:1px solid {GREEN}30;border-radius:4px;padding:1px 6px;'
        f'margin:2px 2px;display:inline-block;">{s}</span>'
        for s in job["matched_skills"][:8]
    )

    reason = job.get("match_reason", "")
    action = job.get("next_action", "")
    skill_pct = job.get("skill_match_pct", 0)

    url = job.get("source_url") or "#"
    loc = f' · {job["location"]}' if job.get("location") else ""

    return f"""
    <div style="background:{CARD};border:1px solid {color}44;border-radius:12px;
                padding:20px 22px;margin-bottom:12px;">
        <div style="display:flex;align-items:flex-start;gap:16px;">
            <div style="width:44px;height:44px;border-radius:10px;flex-shrink:0;
                        background:{bg};border:2px solid {color}44;
                        display:flex;align-items:center;justify-content:center;
                        font-size:17px;font-weight:800;color:{color};">#{rank}</div>
            <div style="flex:1;min-width:0;">
                <div style="display:flex;align-items:center;flex-wrap:wrap;gap:4px;
                            margin-bottom:4px;">
                    <a href="{url}" target="_blank"
                       style="font-size:15px;font-weight:700;color:{TEXT_PRIMARY};
                              text-decoration:none;">{job['title']}</a>
                    {remote_tag}
                </div>
                <p style="font-size:12px;color:{TEXT_SECONDARY};margin:0 0 6px;">
                    {job['company_name']}{loc}{salary}</p>
                {f'<div style="margin-top:4px;line-height:1.8;">{matched_pills}</div>' if matched_pills else ''}
                {f'<p style="font-size:11px;color:{TEXT_MUTED};margin:6px 0 0;">{reason}</p>' if reason else ''}
                {f'<p style="font-size:11px;font-weight:600;color:{color};margin:4px 0 0;">→ {action}</p>' if action else ''}
            </div>
            <div style="text-align:center;flex-shrink:0;min-width:60px;">
                <div style="font-size:28px;font-weight:800;color:{color};
                             font-variant-numeric:tabular-nums;line-height:1;">{score}</div>
                <div style="font-size:9px;color:{TEXT_MUTED};text-transform:uppercase;
                             letter-spacing:0.07em;margin-top:2px;">score</div>
                <div style="font-size:10px;color:{TEXT_MUTED};margin-top:4px;">{skill_pct}% skills</div>
            </div>
        </div>
    </div>"""


def _gap_row(skill: str, pct_of_jobs: int, bar_pct: int) -> str:
    color = ROSE if pct_of_jobs >= 30 else (AMBER if pct_of_jobs >= 15 else TEXT_MUTED)
    return f"""
    <div style="padding:8px 0;border-bottom:1px solid {BORDER};">
        <div style="display:flex;justify-content:space-between;align-items:center;
                    margin-bottom:4px;">
            <span style="font-size:13px;font-weight:600;color:{TEXT_PRIMARY};">{skill}</span>
            <span style="font-size:11px;color:{color};font-weight:700;">{pct_of_jobs}% of jobs</span>
        </div>
        <div style="height:3px;width:100%;background:{BORDER};border-radius:2px;">
            <div style="height:3px;width:{bar_pct}%;background:{color};
                        border-radius:2px;opacity:0.65;"></div>
        </div>
    </div>"""


def _unlock_row(skill: str, count: int, bar_pct: int) -> str:
    color = INDIGO if bar_pct >= 66 else (AMBER if bar_pct >= 33 else TEXT_MUTED)
    return f"""
    <div style="display:flex;align-items:center;gap:12px;padding:8px 0;
                border-bottom:1px solid {BORDER};">
        <div style="flex:1;min-width:0;">
            <div style="display:flex;align-items:center;justify-content:space-between;
                        margin-bottom:4px;">
                <span style="font-size:13px;font-weight:600;color:{TEXT_PRIMARY};">{skill}</span>
                <span style="font-size:11px;color:{color};font-weight:700;">+{count} jobs</span>
            </div>
            <div style="height:3px;width:100%;background:{BORDER};border-radius:2px;">
                <div style="height:3px;width:{bar_pct}%;background:{color};
                            border-radius:2px;opacity:0.8;"></div>
            </div>
        </div>
    </div>"""


# ── Main render ────────────────────────────────────────────────────────────────

def render() -> None:
    try:
        _render_inner()
    except Exception as exc:
        st.error("Career Coach failed to load.", icon="❌")
        with st.expander("Technical details"):
            st.code(str(exc))
        if st.button("🔄 Retry"):
            st.cache_data.clear()
            st.rerun()


def _render_inner() -> None:
    st.title("🎯 AI Career Coach")
    st.caption("Paste your CV — get matched to real jobs and a personalised action plan")
    st.divider()

    # ── API key banner ────────────────────────────────────────────────────────
    if not os.environ.get("OPENAI_API_KEY"):
        st.warning(
            "**OPENAI_API_KEY not set** — CV analysis requires OpenAI. "
            "Add it to your `.env` file or environment variables.",
            icon="⚠️",
        )

    # ── Starter prompts ───────────────────────────────────────────────────────
    STARTERS = [
        ("🐍 Python Backend Dev",
         "Senior Backend Developer · 5 years\nPython, FastAPI, Django, PostgreSQL, "
         "Redis, Docker, Kubernetes, AWS\nBuilt REST APIs serving 1M+ requests/day"),
        ("📊 Data Scientist",
         "Data Scientist · 3 years\nPython, R, Pandas, NumPy, Scikit-learn, "
         "TensorFlow, PyTorch\nSQL, Spark, Airflow, Tableau\nM.Sc. Statistics"),
        ("⚛️ Full-Stack Engineer",
         "Full-Stack Engineer · 4 years\nReact, TypeScript, Next.js, Node.js, "
         "GraphQL\nPostgreSQL, MongoDB, Docker, CI/CD\nB.Sc. Computer Science"),
    ]

    if "coach_cv" not in st.session_state:
        st.session_state["coach_cv"] = ""

    st.markdown(
        f'<p style="font-size:11px;font-weight:700;color:{TEXT_MUTED};'
        f'text-transform:uppercase;letter-spacing:0.07em;margin:0 0 6px;">'
        f'Quick start — try an example profile</p>',
        unsafe_allow_html=True,
    )
    sc1, sc2, sc3 = st.columns(3)
    for col, (label, text) in zip([sc1, sc2, sc3], STARTERS):
        with col:
            if st.button(label, use_container_width=True):
                st.session_state["coach_cv"] = text
                st.rerun()

    st.markdown(section_header("Your CV or resume"), unsafe_allow_html=True)

    col_in, col_act = st.columns([3, 1], gap="large")
    with col_in:
        tab_pdf, tab_text = st.tabs(["📄 Upload PDF", "✏️ Paste Text"])

        with tab_pdf:
            uploaded_file = st.file_uploader(
                "Upload your CV or resume",
                type=["pdf"],
                help="PDF files only · Never stored · Sent to OpenAI for analysis",
            )
            if uploaded_file is not None:
                try:
                    import pdfplumber
                    import io as _io
                    with pdfplumber.open(_io.BytesIO(uploaded_file.read())) as _pdf:
                        _text = ""
                        for _page in _pdf.pages:
                            _extracted = _page.extract_text()
                            if _extracted:
                                _text += _extracted + "\n"
                    if _text.strip():
                        st.success(
                            f"PDF read successfully — {len(_text)} characters extracted"
                        )
                        with st.expander("Preview extracted text"):
                            st.text(_text[:500] + "…")
                        st.session_state["cv_text"] = _text
                    else:
                        st.warning(
                            "Could not extract text from this PDF. "
                            "Try the 'Paste Text' tab instead."
                        )
                except Exception as _pdf_exc:
                    st.error(
                        f"Could not read PDF: {_pdf_exc}. "
                        "Try pasting your CV text instead."
                    )

        with tab_text:
            cv_text_input = st.text_area(
                "CV text",
                value=st.session_state.get("coach_cv", ""),
                placeholder=(
                    "Paste your full CV, LinkedIn About section, or a bullet list:\n\n"
                    "• Job titles + years of experience\n"
                    "• Technologies, tools, and languages you've used\n"
                    "• Degrees and certifications\n\n"
                    "The more detail, the better the match."
                ),
                height=220,
                label_visibility="collapsed",
                key="coach_cv_input",
            )
            if cv_text_input:
                st.session_state["cv_text"] = cv_text_input

        final_cv_text = st.session_state.get("cv_text", "")
        if final_cv_text:
            char_count = len(final_cv_text)
            _cc_color = GREEN if char_count >= 100 else AMBER
            st.markdown(
                f'<p style="font-size:12px;color:{_cc_color};margin:6px 0 0;">'
                f'{char_count} characters · '
                f'{"Good length ✓" if char_count >= 100 else "Add more detail for better results"}'
                f"</p>",
                unsafe_allow_html=True,
            )

    with col_act:
        st.write("")
        run = st.button("🎯 Analyse my CV", use_container_width=True, type="primary")
        if st.button("🗑 Clear", use_container_width=True):
            st.session_state["coach_cv"] = ""
            st.session_state.pop("cv_text", None)
            st.rerun()
        st.markdown(
            f'<p style="font-size:11px;color:{TEXT_MUTED};margin:10px 0 0;line-height:1.6;">'
            f"🔒 Sent to OpenAI for analysis · <b>never stored</b></p>",
            unsafe_allow_html=True,
        )

    if not run:
        st.markdown(
            f"""
            <div style="background:{CARD};border:1px solid {BORDER};border-radius:14px;
                        padding:32px;margin-top:24px;text-align:center;">
                <p style="font-size:36px;margin:0 0 12px;">🎯</p>
                <p style="font-size:16px;font-weight:700;color:{TEXT_PRIMARY};margin:0 0 16px;">
                    What you get</p>
                <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;
                             max-width:600px;margin:0 auto;text-align:left;">
                    {"".join(
                        f'<div style="background:rgba(255,255,255,0.03);border:1px solid {BORDER};'
                        f'border-radius:10px;padding:14px 16px;">'
                        f'<p style="font-size:18px;margin:0 0 6px;">{icon}</p>'
                        f'<p style="font-size:13px;font-weight:600;color:{TEXT_PRIMARY};margin:0 0 4px;">{title}</p>'
                        f'<p style="font-size:12px;color:{TEXT_MUTED};margin:0;">{desc}</p>'
                        f'</div>'
                        for icon, title, desc in [
                            ("🪪", "Your extracted profile", "Skills, seniority, experience years"),
                            ("💼", "Top 3 job matches", "Real jobs from the DB scored against your CV"),
                            ("📉", "Skill gap report", "What you're missing across all roles"),
                            ("⚡", "Unlock more jobs", "Which skills would open the most doors"),
                        ]
                    )}
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        return

    if not final_cv_text.strip():
        st.warning("Please upload a PDF or paste your CV first.", icon="⚠️")
        return

    # ── Run AI extraction ──────────────────────────────────────────────────────
    try:
        with st.spinner("Reading your CV with AI…"):
            profile = extract_cv_profile(final_cv_text, get_settings().openai_api_key)
    except Exception as _ai_exc:
        logger.warning("CV profile extraction failed: %s", _ai_exc)
        _show_openai_error(_ai_exc)
        return

    if not profile or not profile.get("skills"):
        st.warning(
            "No skills found in the text. Try adding more detail — "
            "job titles, tools, languages, frameworks.",
            icon="⚠️",
        )
        return

    user_skills: set[str] = set(profile["skills"])

    with st.spinner("Matching against live job database…"):
        try:
            jobs_df = jobs_for_scoring(limit=500)
        except Exception as exc:
            st.error(f"Could not load jobs from the database: {exc}", icon="❌")
            return

    top_matches  = match_jobs(
        user_skills,
        jobs_df,
        top_n=3,
        user_seniority=profile.get("seniority"),
        user_role_targets=profile.get("role_types") or [],
    )
    unlock_gains = compute_unlock_gains(user_skills, jobs_df, top_n=5)

    # ── Section 1: Extracted profile ──────────────────────────────────────────
    st.markdown(section_header("Your extracted profile"), unsafe_allow_html=True)

    seniority_color = {
        "junior":   CYAN,
        "mid":      INDIGO,
        "senior":   GREEN,
        "lead":     AMBER,
        "director": ROSE,
    }.get(str(profile.get("seniority", "mid")).lower(), INDIGO)

    skill_pills = "".join(
        _pill(s, INDIGO, INDIGO_SOFT) for s in sorted(user_skills)[:40]
    )

    st.markdown(
        f"""
        <div style="background:{CARD};border:1px solid {BORDER};border-radius:12px;
                    padding:20px 24px;margin-bottom:16px;">
            <div style="display:flex;align-items:flex-start;gap:20px;flex-wrap:wrap;">
                <div style="flex:1;min-width:200px;">
                    <p style="font-size:11px;font-weight:700;color:{TEXT_MUTED};
                               text-transform:uppercase;letter-spacing:0.07em;margin:0 0 6px;">
                        Summary</p>
                    <p style="font-size:13px;color:{TEXT_SECONDARY};margin:0;line-height:1.6;">
                        {profile.get('summary') or 'Profile extracted.'}</p>
                </div>
                <div style="display:flex;gap:12px;flex-wrap:wrap;flex-shrink:0;">
                    <div style="text-align:center;padding:12px 16px;
                                background:rgba(255,255,255,0.03);
                                border:1px solid {seniority_color}33;border-radius:10px;">
                        <p style="font-size:18px;font-weight:800;color:{seniority_color};margin:0;">
                            {str(profile.get('seniority','?')).title()}</p>
                        <p style="font-size:10px;color:{TEXT_MUTED};margin:2px 0 0;
                                   text-transform:uppercase;letter-spacing:0.07em;">Level</p>
                    </div>
                    <div style="text-align:center;padding:12px 16px;
                                background:rgba(255,255,255,0.03);
                                border:1px solid {AMBER}33;border-radius:10px;">
                        <p style="font-size:18px;font-weight:800;color:{AMBER};margin:0;">
                            {profile.get('experience_years', 0)}yr</p>
                        <p style="font-size:10px;color:{TEXT_MUTED};margin:2px 0 0;
                                   text-transform:uppercase;letter-spacing:0.07em;">Exp.</p>
                    </div>
                    <div style="text-align:center;padding:12px 16px;
                                background:rgba(255,255,255,0.03);
                                border:1px solid {INDIGO}33;border-radius:10px;">
                        <p style="font-size:18px;font-weight:800;color:{INDIGO};margin:0;">
                            {len(user_skills)}</p>
                        <p style="font-size:10px;color:{TEXT_MUTED};margin:2px 0 0;
                                   text-transform:uppercase;letter-spacing:0.07em;">Skills</p>
                    </div>
                </div>
            </div>
            <div style="margin-top:14px;">
                <p style="font-size:11px;font-weight:700;color:{TEXT_MUTED};
                           text-transform:uppercase;letter-spacing:0.07em;margin:0 0 8px;">
                    Detected skills</p>
                <div style="line-height:2.2;">{skill_pills}</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.divider()

    # ── Section 2: Top job matches ────────────────────────────────────────────
    st.markdown(
        section_header(
            "Top 3 job matches",
            "Best-fit jobs from the live database — weighted by skills, seniority, and role",
        ),
        unsafe_allow_html=True,
    )

    if all(j["score"] == 0 for j in top_matches):
        st.info(
            "No skill-tagged jobs found. Run the pipeline to populate job-skill links, "
            "then try again.",
            icon="ℹ️",
        )
    else:
        for i, job in enumerate(top_matches, 1):
            st.markdown(_job_card(job, i), unsafe_allow_html=True)

    st.divider()

    # ── Sections 3 + 4: Gap report & Action plan ──────────────────────────────
    left, right = st.columns(2, gap="large")

    with left:
        all_skills_flat: list[str] = []
        for _, row in jobs_df.iterrows():
            all_skills_flat.extend(row.get("skills_list") or [])

        total_skill_freq   = Counter(s.lower() for s in all_skills_flat)
        jobs_with_skills   = jobs_df[jobs_df["skills_list"].apply(bool)].shape[0]
        user_lower         = {s.lower() for s in user_skills}

        gap_items = [
            (skill.title(), count)
            for skill, count in total_skill_freq.most_common(10)
            if skill not in user_lower
        ]

        st.markdown(
            section_header(
                "Skill gap report",
                f"Top skills you're missing across {jobs_with_skills:,} tagged jobs",
            ),
            unsafe_allow_html=True,
        )

        if gap_items:
            max_count = gap_items[0][1]
            gap_html = "".join(
                _gap_row(
                    skill,
                    round(count / max(jobs_with_skills, 1) * 100),
                    round(count / max(max_count, 1) * 100),
                )
                for skill, count in gap_items
            )
            st.markdown(
                f'<div style="background:{CARD};border:1px solid {BORDER};'
                f'border-radius:12px;padding:20px 22px;">{gap_html}</div>',
                unsafe_allow_html=True,
            )
        else:
            st.success("Full coverage across all top skills!", icon="✅")

    with right:
        st.markdown(
            section_header(
                "Unlock more jobs",
                "Learn one of these to immediately expand your match count",
            ),
            unsafe_allow_html=True,
        )

        if unlock_gains:
            max_gain  = unlock_gains[0][1]
            gain_html = "".join(
                _unlock_row(skill, count, round(count / max(max_gain, 1) * 100))
                for skill, count in unlock_gains
            )
            st.markdown(
                f'<div style="background:{CARD};border:1px solid {INDIGO}33;'
                f'border-radius:12px;padding:20px 22px;">{gain_html}</div>',
                unsafe_allow_html=True,
            )

            top_skill, top_count = unlock_gains[0]
            st.markdown(
                f"""
                <div style="background:{INDIGO}0f;border:1px solid {INDIGO}33;
                            border-radius:10px;padding:14px 18px;margin-top:12px;">
                    <p style="font-size:13px;color:{TEXT_PRIMARY};margin:0;line-height:1.6;">
                        <b style="color:{INDIGO};">Top tip:</b> Adding
                        <b style="color:{INDIGO};">{top_skill}</b> to your CV would
                        qualify you for <b>{top_count}</b> more
                        {"listing" if top_count == 1 else "listings"} in our database.
                    </p>
                </div>
                """,
                unsafe_allow_html=True,
            )
        else:
            st.info(
                "No unlock data yet — run the pipeline to populate job skill tags.",
                icon="ℹ️",
            )

    # ── Write to session state for cross-page personalisation ────────────────
    st.session_state["user_role"]      = str(profile.get("seniority", "")) or None
    st.session_state["user_seniority"] = str(profile.get("seniority", "")) or None
    if unlock_gains:
        st.session_state["top_gap_skill"] = unlock_gains[0][0]
    if top_matches:
        st.session_state["coach_top_matches"] = [
            {"title": j.get("title", ""), "company": j.get("company_name", ""), "score": j.get("score", 0)}
            for j in top_matches
        ]

    st.divider()

    # ── Your Next Move ────────────────────────────────────────────────────────
    next_skill  = unlock_gains[0][0] if unlock_gains else None
    next_job    = top_matches[0] if top_matches and top_matches[0].get("score", 0) > 0 else None
    seniority   = str(profile.get("seniority", "")).title()

    if next_skill or next_job:
        from urllib.parse import quote_plus as _qp
        items_html = ""
        if next_skill:
            learn_url = f"https://www.google.com/search?q=learn+{_qp(next_skill)}+tutorial"
            items_html += (
                f'<div style="display:flex;align-items:flex-start;gap:14px;padding:14px 0;'
                f'border-bottom:1px solid #21262d;">'
                f'<div style="width:34px;height:34px;border-radius:10px;flex-shrink:0;'
                f'background:rgba(99,102,241,0.12);display:flex;align-items:center;'
                f'justify-content:center;font-size:16px;">🎯</div>'
                f'<div style="flex:1;">'
                f'<p style="font-size:14px;font-weight:700;color:#e6edf3;margin:0 0 3px;">'
                f'Learn {next_skill}</p>'
                f'<p style="font-size:12px;color:#8b949e;margin:0;">'
                f'This single skill would qualify you for the most additional jobs '
                f'in our live database.</p>'
                f'</div>'
                f'<a href="{learn_url}" target="_blank" '
                f'style="font-size:12px;font-weight:600;color:{INDIGO};text-decoration:none;'
                f'border:1px solid {INDIGO}44;border-radius:7px;padding:5px 12px;'
                f'white-space:nowrap;flex-shrink:0;">Start →</a>'
                f'</div>'
            )
        if next_job:
            job_url = next_job.get("source_url", "")
            items_html += (
                f'<div style="display:flex;align-items:flex-start;gap:14px;padding:14px 0;">'
                f'<div style="width:34px;height:34px;border-radius:10px;flex-shrink:0;'
                f'background:rgba(16,185,129,0.1);display:flex;align-items:center;'
                f'justify-content:center;font-size:16px;">💼</div>'
                f'<div style="flex:1;">'
                f'<p style="font-size:14px;font-weight:700;color:#e6edf3;margin:0 0 3px;">'
                f'Apply to {next_job.get("title", "Top Match")} at '
                f'{next_job.get("company_name", "")}</p>'
                f'<p style="font-size:12px;color:#8b949e;margin:0;">'
                f'Your #1 job match — {int(next_job.get("score", 0))}% skills overlap.</p>'
                f'</div>'
                + (
                    f'<a href="{job_url}" target="_blank" '
                    f'style="font-size:12px;font-weight:600;color:{GREEN};text-decoration:none;'
                    f'border:1px solid {GREEN}44;border-radius:7px;padding:5px 12px;'
                    f'white-space:nowrap;flex-shrink:0;">Apply →</a>'
                    if job_url else ""
                )
                + f'</div>'
            )

        st.markdown(
            section_header(
                "Your Next Move",
                "Two concrete actions to take based on your profile",
            ),
            unsafe_allow_html=True,
        )
        st.markdown(
            f'<div style="background:#0d1117;border:1px solid #21262d;'
            f'border-radius:12px;padding:4px 20px;">{items_html}</div>',
            unsafe_allow_html=True,
        )
        st.divider()

    tagged = jobs_df[jobs_df["skills_list"].apply(bool)].shape[0]
    st.caption(
        f"Matched against {len(jobs_df):,} jobs · {tagged:,} have skill tags · "
        f"Analysis powered by GPT-4o-mini"
    )
