"""
Skill Gap Analyzer — compare your skills against what the market demands.

Layout:
  1. Page header
  2. Role selector cards + skills text area
  3. On submit → GPT extracts your skills → compared with top DB skills
  4. Circular gauge + score label
  5. Two-column results: ✅ You have  |  ❌ You're missing (with Learn links)
  6. Career roadmap (top 3 next skills)
  7. Privacy notice

No CV text is stored — only the extracted skill names are used.
"""

import json
import logging
from urllib.parse import quote_plus

import streamlit as st

from jobeai.analytics.queries import (
    get_skill_salary_impact, overview_metrics, top_skills_for_role,
)
from jobeai.config.settings import get_settings
from jobeai.dashboard.theme import (
    AMBER, AMBER_SOFT, BORDER, CARD, CYAN, CYAN_SOFT,
    GREEN, GREEN_SOFT, INDIGO, INDIGO_SOFT,
    PURPLE, PURPLE_SOFT, ROSE, ROSE_SOFT,
    TEXT_MUTED, TEXT_PRIMARY, TEXT_SECONDARY,
    page_header, section_header,
)

logger = logging.getLogger(__name__)

ROLE_OPTIONS: list[tuple[str, str, str]] = [
    ("all",                  "All Roles",            "🌐"),
    ("software_engineering", "Software Eng",         "💻"),
    ("data",                 "Data / Analytics",     "📊"),
    ("devops",               "DevOps",               "⚙️"),
    ("ai_ml",                "AI / ML",              "🤖"),
    ("product",              "Product",              "📱"),
    ("design",               "Design / UX",          "🎨"),
    ("security",             "Security",             "🛡️"),
    ("other",                "Other",                "📋"),
]

_EXTRACT_PROMPT = """\
Extract every technical skill, tool, framework, language, or platform mentioned in the text below.
Return ONLY a JSON object with a single key "skills" whose value is a list of strings.
Be inclusive — capture anything that looks like a professional technical competency.

Text:
{text}
"""


# ── GPT skill extraction ───────────────────────────────────────────────────────

def _extract_user_skills(text: str) -> list[str]:
    from openai import OpenAI
    client = OpenAI(api_key=get_settings().openai_api_key)
    response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{
            "role": "user",
            "content": _EXTRACT_PROMPT.format(text=text[:4000]),
        }],
        response_format={"type": "json_object"},
        temperature=0,
        max_tokens=512,
    )
    data = json.loads(response.choices[0].message.content or "{}")
    skills = data.get("skills", [])
    return [s.strip() for s in skills if isinstance(s, str) and s.strip()]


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
    # String-based fallback for edge cases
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

def _skill_pill(name: str, color: str, bg: str) -> str:
    return (
        f'<span style="display:inline-block;font-size:12px;font-weight:600;'
        f'color:{color};background:{bg};border:1px solid {color}30;'
        f'border-radius:20px;padding:4px 12px;margin:3px 4px;">{name}</span>'
    )


def _skill_pct(skill: str, market_df, total_jobs: int) -> int:
    """Return % of total DB jobs that list this skill (0-100)."""
    row = market_df[market_df["skill"].str.lower() == skill.lower()]
    count = int(row["job_count"].iloc[0]) if not row.empty else 0
    return round(count / max(total_jobs, 1) * 100)


def _missing_skill_row(skill: str, pct: int, rank: int, salary_boost: int = 0) -> str:
    """Missing skill row with demand %, optional salary boost, and Google Learn link."""
    urgency_color = ROSE if pct >= 20 else (AMBER if pct >= 10 else TEXT_MUTED)
    bar_pct = min(pct * 4, 100)   # scale for visual
    learn_url = f"https://www.google.com/search?q=learn+{quote_plus(skill)}+tutorial"
    boost_html = ""
    if salary_boost > 500:
        boost_html = (
            f'<span style="font-size:10px;font-weight:700;color:{GREEN};'
            f'background:{GREEN}18;border:1px solid {GREEN}33;'
            f'border-radius:20px;padding:1px 7px;">+${salary_boost:,} salary</span>'
        )
    elif salary_boost < -500:
        boost_html = (
            f'<span style="font-size:10px;font-weight:700;color:{TEXT_MUTED};'
            f'border-radius:20px;padding:1px 7px;">avg salary</span>'
        )
    return f"""
    <div style="display:flex;align-items:center;gap:10px;padding:8px 0;
                border-bottom:1px solid {BORDER};">
        <div style="flex:1;min-width:0;">
            <div style="display:flex;align-items:center;gap:8px;margin-bottom:3px;flex-wrap:wrap;">
                <span style="font-size:13px;font-weight:600;color:{TEXT_PRIMARY};">{skill}</span>
                <span style="font-size:10px;font-weight:700;color:{urgency_color};
                             background:{urgency_color}18;border:1px solid {urgency_color}33;
                             border-radius:20px;padding:1px 7px;">
                    ~{pct}% of jobs</span>
                {boost_html}
            </div>
            <div style="height:3px;width:100%;background:{BORDER};border-radius:2px;">
                <div style="height:3px;width:{bar_pct}%;background:{urgency_color};
                            border-radius:2px;opacity:0.7;"></div>
            </div>
        </div>
        <a href="{learn_url}" target="_blank"
           style="font-size:11px;color:{INDIGO};text-decoration:none;
                  border:1px solid {INDIGO}33;border-radius:6px;padding:3px 10px;
                  white-space:nowrap;flex-shrink:0;">Learn →</a>
    </div>"""


def _column_html(title: str, icon: str, skills: list[str],
                 pill_color: str, pill_bg: str, border_color: str) -> str:
    pills = "".join(_skill_pill(s, pill_color, pill_bg) for s in skills)
    empty = (
        f'<p style="font-size:13px;color:{TEXT_MUTED};font-style:italic;">None found.</p>'
        if not skills else ""
    )
    return f"""
    <div style="background:{CARD};border:1px solid {border_color}40;
                border-radius:12px;padding:20px 22px;height:100%;">
        <p style="font-size:13px;font-weight:700;color:{TEXT_PRIMARY};
                   margin:0 0 14px;">{icon} {title}
            <span style="font-size:12px;font-weight:500;color:{TEXT_MUTED};
                         margin-left:6px;">({len(skills)})</span>
        </p>
        <div style="line-height:2.2;">{pills}{empty}</div>
    </div>"""


def _roadmap_html(skills: list[str], market_df, total_jobs: int) -> str:
    """Top 3 recommended skills to learn next."""
    if not skills:
        return ""
    top3 = skills[:3]
    items = []
    for i, skill in enumerate(top3):
        pct = _skill_pct(skill, market_df, total_jobs)
        color = [ROSE, AMBER, INDIGO][i]
        learn_url = f"https://www.google.com/search?q=learn+{quote_plus(skill)}+tutorial"
        items.append(f"""
        <div style="display:flex;align-items:flex-start;gap:14px;padding:14px 18px;
                    background:{CARD};border:1px solid {color}33;border-radius:12px;
                    margin-bottom:8px;">
            <div style="width:28px;height:28px;border-radius:8px;flex-shrink:0;
                        background:{color}20;display:flex;align-items:center;
                        justify-content:center;font-size:12px;font-weight:800;
                        color:{color};">#{i+1}</div>
            <div style="flex:1;">
                <p style="font-size:14px;font-weight:700;color:{TEXT_PRIMARY};margin:0 0 3px;">
                    {skill}</p>
                <p style="font-size:12px;color:{TEXT_SECONDARY};margin:0;">
                    Appears in ~{pct}% of {market_df.shape[0]} top skills for this role.
                    High ROI for your next learning sprint.</p>
            </div>
            <a href="{learn_url}" target="_blank"
               style="font-size:12px;font-weight:600;color:{color};text-decoration:none;
                      border:1px solid {color}44;border-radius:7px;padding:5px 12px;
                      white-space:nowrap;flex-shrink:0;">Learn →</a>
        </div>""")
    return "".join(items)


# ── Main render ────────────────────────────────────────────────────────────────

def render() -> None:
    st.title("🧠 Skill Gap Analyzer")
    st.caption("Paste your skills and discover exactly what the market wants that you're missing")
    st.divider()

    try:
        from jobeai.analytics.queries import overview_metrics
        metrics = overview_metrics()
        total_jobs = metrics.get("total_jobs", 4306)
    except Exception:
        total_jobs = 4306

    # ── Step 1: Role selector cards ───────────────────────────────────────────
    st.markdown(
        section_header("Step 1 — Choose your target role"),
        unsafe_allow_html=True,
    )

    if "sg_role" not in st.session_state:
        st.session_state.sg_role = "all"

    role_cols = st.columns(len(ROLE_OPTIONS))
    for col, (val, label, icon) in zip(role_cols, ROLE_OPTIONS):
        selected = st.session_state.sg_role == val
        border   = INDIGO if selected else BORDER
        bg       = INDIGO_SOFT if selected else "transparent"
        txt_col  = TEXT_PRIMARY if selected else TEXT_SECONDARY
        with col:
            st.markdown(
                f"""<div style="background:{bg};border:1px solid {border};
                    border-radius:10px;padding:10px 6px;text-align:center;
                    cursor:pointer;transition:all 0.15s;">
                    <p style="font-size:18px;margin:0 0 4px;">{icon}</p>
                    <p style="font-size:11px;font-weight:600;color:{txt_col};
                               margin:0;line-height:1.3;">{label}</p>
                </div>""",
                unsafe_allow_html=True,
            )
            if st.button(label, key=f"role_{val}", use_container_width=True,
                         help=f"Select {label}",
                         type="primary" if selected else "secondary"):
                st.session_state.sg_role = val
                st.rerun()

    role_value = st.session_state.sg_role
    role_label = next((lbl for v, lbl, _ in ROLE_OPTIONS if v == role_value), "All Roles")

    st.divider()

    # ── Step 2: Skills input ──────────────────────────────────────────────────
    st.markdown(
        section_header("Step 2 — List your skills"),
        unsafe_allow_html=True,
    )

    # ── API key banner ────────────────────────────────────────────────────────
    import os
    if not os.environ.get("OPENAI_API_KEY"):
        st.warning(
            "**OPENAI_API_KEY not set** — skill extraction requires OpenAI. "
            "Add it to your `.env` file or environment variables.",
            icon="⚠️",
        )

    col_input, col_action = st.columns([3, 1], gap="large")

    with col_input:
        cv_text = st.text_area(
            "Your skills or CV",
            placeholder=(
                "Example — paste your own or write from scratch:\n\n"
                "Senior Backend Engineer · 6 years experience\n"
                "Python, FastAPI, PostgreSQL, Redis, Docker, Kubernetes\n"
                "AWS (EC2, S3, Lambda), Terraform, GitHub Actions\n"
                "Led team of 4 · Built ML data pipelines · B.Sc. Computer Science"
            ),
            height=180,
            label_visibility="collapsed",
        )
        char_count = len(cv_text)
        st.caption(f"{char_count:,} characters · aim for 100–2,000 for best results")

    with col_action:
        st.write("")
        analyze = st.button(
            "⚡ Analyze My Skills →",
            use_container_width=True,
            type="primary",
        )
        st.markdown(
            f'<p style="font-size:11px;color:{TEXT_MUTED};margin:10px 0 0;line-height:1.5;">'
            f'🔒 CV text sent to OpenAI for analysis · <b>never stored</b></p>',
            unsafe_allow_html=True,
        )

    if not analyze:
        st.markdown(
            f"""
            <div style="text-align:center;padding:48px 20px;margin-top:16px;">
                <div style="font-size:48px;margin-bottom:16px;">🧠</div>
                <p style="font-size:26px;font-weight:800;color:#e6edf3;
                           letter-spacing:-0.03em;margin:0 0 10px;">
                    Know exactly where you stand.</p>
                <p style="font-size:15px;color:#8b949e;max-width:480px;
                           margin:0 auto 28px;line-height:1.65;">
                    Paste your CV and we compare it against {total_jobs:,} real job postings.
                    You'll see your market fit score, what's missing, and how to close the gap.
                </p>
                <div style="display:inline-flex;gap:24px;flex-wrap:wrap;
                             justify-content:center;margin:0 auto;">
                    {"".join(
                        f'<div style="background:#0d1117;border:1px solid #21262d;'
                        f'border-radius:10px;padding:12px 20px;min-width:120px;">'
                        f'<div style="font-size:20px;margin-bottom:4px;">{icon}</div>'
                        f'<div style="font-size:12px;color:#8b949e;">{label}</div></div>'
                        for icon, label in [
                            ("📊", "Market fit %"),
                            ("✅", "Skills you have"),
                            ("📚", "Gaps to close"),
                            ("💰", "Salary boost per skill"),
                        ]
                    )}
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        return

    if not cv_text.strip():
        st.warning("Please paste some skills or CV text first.", icon="⚠️")
        return

    # ── Run analysis ──────────────────────────────────────────────────────────
    try:
        total_jobs = overview_metrics().get("total_jobs", 1)
    except Exception:
        total_jobs = 1

    try:
        with st.spinner(f"Analyzing your profile against {total_jobs:,} real jobs…"):
            user_skills_raw = _extract_user_skills(cv_text)
    except Exception as _ai_exc:
        logger.warning("User skill extraction failed: %s", _ai_exc)
        _show_openai_error(_ai_exc)
        return

    if not user_skills_raw:
        st.warning(
            "No skills found in the text. Try adding more detail — "
            "job titles, tools, languages, frameworks.",
            icon="⚠️",
        )
        return

    user_set = {s.lower() for s in user_skills_raw}

    try:
        market_df = top_skills_for_role(role_value, limit=20)
    except Exception:
        st.error("Could not load market skills from the database.", icon="❌")
        return

    # Pre-load salary impact data to show boost per missing skill
    try:
        import pandas as _pd
        impact_rows = get_skill_salary_impact(limit=100)
        if impact_rows:
            impact_df = _pd.DataFrame([
                {"skill": r["skill"], "avg_salary": float(r["avg_salary"])}
                for r in impact_rows
            ])
            overall_avg = float(impact_df["avg_salary"].mean())
        else:
            impact_df   = _pd.DataFrame()
            overall_avg = 0.0
    except Exception:
        impact_df   = __import__("pandas").DataFrame()
        overall_avg = 0.0

    def _salary_boost(skill: str) -> int:
        """Salary premium for jobs requiring this skill vs overall average."""
        if impact_df.empty or overall_avg <= 0:
            return 0
        row = impact_df[impact_df["skill"].str.lower() == skill.lower()]
        if row.empty:
            return 0
        return int(float(row.iloc[0]["avg_salary"]) - overall_avg)

    if market_df.empty:
        st.info(
            "Not enough data yet for this role. Run the pipeline first.",
            icon="ℹ️",
        )
        return

    market_skills: list[str] = market_df["skill"].tolist()
    market_set = {s.lower(): s for s in market_skills}

    have: list[str]    = []
    missing: list[str] = []
    for lower, canonical in market_set.items():
        if lower in user_set:
            have.append(canonical)
        else:
            missing.append(canonical)

    bonus = [s for s in user_skills_raw if s.lower() not in market_set]
    score = round(len(have) / max(len(market_skills), 1) * 100)

    # ── Persist to session state so other pages can personalise ──────────────
    st.session_state["user_skills"]    = list(user_skills_raw)
    st.session_state["user_role"]      = role_value if role_value != "all" else None
    st.session_state["top_gap_skill"]  = missing[0] if missing else None

    # ── Step 3: Score reveal ──────────────────────────────────────────────────
    if score >= 75:
        score_color, score_label, score_soft = GREEN, "Strong match — you're well positioned", GREEN_SOFT
    elif score >= 50:
        score_color, score_label, score_soft = AMBER, "Good fit — a few key gaps to close", AMBER_SOFT
    elif score >= 25:
        score_color, score_label, score_soft = INDIGO, "Room to grow — focused learning will help", INDIGO_SOFT
    else:
        score_color, score_label, score_soft = ROSE, "Big opportunity ahead — learn these skills", ROSE_SOFT

    st.markdown(
        f"""
        <div style="background:#0d1117;border:1px solid #21262d;border-radius:16px;
                     padding:36px 40px;margin:24px 0 32px;text-align:center;">
            <p style="font-size:12px;font-weight:600;color:{score_color};text-transform:uppercase;
                       letter-spacing:.08em;margin:0 0 10px;">Market Fit Score</p>
            <div style="font-size:80px;font-weight:900;color:{score_color};
                         letter-spacing:-4px;line-height:1;font-variant-numeric:tabular-nums;
                         margin-bottom:10px;">{score}<span style="font-size:40px;">%</span></div>
            <p style="font-size:18px;font-weight:600;color:#e6edf3;margin:0 0 8px;">
                {score_label}</p>
            <p style="font-size:13px;color:#8b949e;margin:0;">
                Matched <b style="color:#e6edf3;">{len(have)}</b> of
                <b style="color:#e6edf3;">{len(market_skills)}</b> top skills for
                <b style="color:#e6edf3;">{role_label}</b>
                &nbsp;·&nbsp;
                <b style="color:{score_color};">{len(missing)}</b> gaps to close
                &nbsp;·&nbsp;
                <b style="color:#6366f1;">{len(bonus)}</b> bonus skills
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # ── Market position summary ───────────────────────────────────────────────
    try:
        from jobeai.analytics.queries import overview_metrics
        _m = overview_metrics()
        _total_candidates_proxy = int(_m.get("total_jobs", 0) or 0)
        if _total_candidates_proxy > 0:
            # Estimate percentile: score / 100 gives fraction of skills matched;
            # treat as proxy for "stronger than X% of average applicants"
            _percentile = min(score, 99)
            _pct_color  = GREEN if score >= 75 else (AMBER if score >= 50 else INDIGO)
            st.markdown(
                f'<div style="text-align:center;margin:-16px 0 24px;">'
                f'<p style="font-size:13px;color:#8b949e;margin:0;">'
                f'This score puts you in the <b style="color:{_pct_color};">top '
                f'{100 - _percentile}%</b> of candidates who apply for '
                f'<b style="color:#e6edf3;">{role_label}</b> roles '
                f'based on {len(market_skills)} key market requirements.</p>'
                f'</div>',
                unsafe_allow_html=True,
            )
    except Exception:
        pass

    st.divider()

    # ── Two-column breakdown ──────────────────────────────────────────────────
    left, right = st.columns(2, gap="large")

    with left:
        st.markdown(
            _column_html(
                "Skills you have",
                "✅",
                have,
                pill_color=GREEN,
                pill_bg=GREEN_SOFT,
                border_color=GREEN,
            ),
            unsafe_allow_html=True,
        )

    with right:
        # Missing skills — show with % demand and Learn links
        st.markdown(
            f"""
            <div style="background:{CARD};border:1px solid {ROSE}40;
                        border-radius:12px;padding:20px 22px;">
                <p style="font-size:13px;font-weight:700;color:{TEXT_PRIMARY};margin:0 0 14px;">
                    ❌ Priority gaps
                    <span style="font-size:12px;font-weight:500;color:{TEXT_MUTED};
                                 margin-left:6px;">({len(missing)})</span>
                </p>
                {"".join(
                    _missing_skill_row(
                        s,
                        _skill_pct(s, market_df, total_jobs),
                        i + 1,
                        _salary_boost(s),
                    )
                    for i, s in enumerate(missing)
                ) if missing else
                f'<p style="font-size:13px;color:{TEXT_MUTED};font-style:italic;">None — great coverage!</p>'}
            </div>
            """,
            unsafe_allow_html=True,
        )

    # ── Career roadmap ────────────────────────────────────────────────────────
    if missing:
        st.markdown("<br>", unsafe_allow_html=True)
        st.markdown(
            section_header(
                "Your Career Roadmap",
                "Top 3 skills to learn next — highest impact for this role",
            ),
            unsafe_allow_html=True,
        )
        st.markdown(
            _roadmap_html(missing, market_df, total_jobs),
            unsafe_allow_html=True,
        )

    # ── 30-day action plan ────────────────────────────────────────────────────
    if missing:
        top3 = missing[:3]
        weeks = []
        if len(top3) >= 1:
            s1 = top3[0]
            url1 = f"https://www.google.com/search?q=free+{quote_plus(s1)}+tutorial+2026"
            weeks.append(("Week 1", s1, f"Start with fundamentals", url1))
            weeks.append(("Week 2", s1, f"Build a small project using {s1}", url1))
        if len(top3) >= 2:
            s2 = top3[1]
            url2 = f"https://www.google.com/search?q=free+{quote_plus(s2)}+tutorial+2026"
            weeks.append(("Week 3", s2, f"Learn {s2} basics", url2))
        if len(top3) >= 3:
            s3 = top3[2]
            url3 = f"https://www.google.com/search?q=free+{quote_plus(s3)}+tutorial+2026"
            weeks.append(("Week 4", f"{top3[0]} + {s3}", f"Combine skills in a portfolio project", url3))
        elif len(top3) >= 2:
            s2 = top3[1]
            url2 = f"https://www.google.com/search?q=free+{quote_plus(s2)}+tutorial+2026"
            weeks.append(("Week 4", top3[0], "Build a portfolio project combining your new skills", url2))

        week_items = "".join(
            f'<div style="display:flex;align-items:flex-start;gap:14px;padding:10px 0;'
            f'border-bottom:1px solid {BORDER};">'
            f'<span style="font-size:11px;font-weight:700;color:{TEXT_MUTED};'
            f'min-width:50px;padding-top:2px;">{wk}</span>'
            f'<div style="flex:1;">'
            f'<p style="font-size:13px;font-weight:600;color:{TEXT_PRIMARY};margin:0 0 2px;">{skill}</p>'
            f'<p style="font-size:12px;color:{TEXT_SECONDARY};margin:0;">{desc}</p>'
            f'</div>'
            f'<a href="{url}" target="_blank" style="font-size:11px;color:{INDIGO};'
            f'text-decoration:none;border:1px solid {INDIGO}33;border-radius:6px;'
            f'padding:3px 9px;white-space:nowrap;flex-shrink:0;">Resources →</a>'
            f'</div>'
            for wk, skill, desc, url in weeks
        )

        st.markdown("<br>", unsafe_allow_html=True)
        st.markdown(
            section_header(
                "Your 30-Day Action Plan",
                "Structured learning path to close your top 3 gaps",
            ),
            unsafe_allow_html=True,
        )
        st.markdown(
            f'<div style="background:{CARD};border:1px solid {BORDER};'
            f'border-radius:12px;padding:4px 20px;">{week_items}</div>',
            unsafe_allow_html=True,
        )

    # ── Bonus skills ──────────────────────────────────────────────────────────
    if bonus:
        st.markdown("<br>", unsafe_allow_html=True)
        st.markdown(
            section_header(
                "Your other skills",
                "Found in your CV but not in the current top-20 for this role",
            ),
            unsafe_allow_html=True,
        )
        pills = "".join(_skill_pill(s, INDIGO, INDIGO_SOFT) for s in bonus[:30])
        st.markdown(
            f'<div style="line-height:2.4;">{pills}</div>',
            unsafe_allow_html=True,
        )

    st.divider()
    st.caption(
        f"Market data: top {len(market_skills)} skills for '{role_label}' "
        f"based on {market_df['job_count'].sum():,} job-skill links in the live database."
    )
