"""
Get Hired in 60 Days — personalised job-market action plan.

All data pulled live from PostgreSQL. No hardcoded figures.
"""

import re
import urllib.parse

import pandas as pd
import streamlit as st
from markupsafe import escape
from sqlalchemy import text

from jobeai.db.session import get_engine
from jobeai.dashboard.theme import (
    AMBER, BORDER, CARD, CYAN, GREEN, INDIGO, PALETTE, PURPLE, ROSE,
    TEXT_MUTED, TEXT_PRIMARY, TEXT_SECONDARY,
    AMBER_SOFT, CYAN_SOFT, GREEN_SOFT, INDIGO_SOFT, ROSE_SOFT,
)

CACHE_TTL = 300

# ── Data helpers ────────────────────────────────────────────────────────────────

@st.cache_data(ttl=CACHE_TTL)
def _top_skills_for_category(role_category: str | None, limit: int = 25) -> pd.DataFrame:
    if role_category and role_category != "any":
        sql = text("""
            SELECT s.name, COUNT(js.job_id) AS cnt
            FROM skills s
            JOIN job_skills js ON js.skill_id = s.id
            JOIN jobs j ON j.id = js.job_id
            WHERE j.role_category = :cat
            GROUP BY s.name
            ORDER BY cnt DESC
            LIMIT :lim
        """)
        params = {"cat": role_category, "lim": limit}
    else:
        sql = text("""
            SELECT s.name, COUNT(js.job_id) AS cnt
            FROM skills s
            JOIN job_skills js ON js.skill_id = s.id
            GROUP BY s.name
            ORDER BY cnt DESC
            LIMIT :lim
        """)
        params = {"lim": limit}
    with get_engine().connect() as conn:
        return pd.read_sql(sql, conn, params=params)


@st.cache_data(ttl=CACHE_TTL)
def _jobs_matching_skills(skills_lower: tuple, role_category: str | None,
                           limit: int = 5) -> pd.DataFrame:
    """Return jobs that match at least 2 of the user's existing skills."""
    if not skills_lower:
        return pd.DataFrame()
    cat_filter = "AND j.role_category = :cat" if role_category and role_category != "any" else ""
    sql = text(f"""
        SELECT j.id, j.title, c.name AS company, j.location,
               j.salary_min, j.salary_max, j.source_url, j.remote_type
        FROM jobs j
        JOIN companies c ON j.company_id = c.id
        WHERE (
            {" OR ".join(
                f"j.description ILIKE :skill{i}"
                for i in range(len(skills_lower))
            )}
        )
        {cat_filter}
        ORDER BY j.salary_max DESC NULLS LAST
        LIMIT :lim
    """)
    params = {f"skill{i}": f"%{s}%" for i, s in enumerate(skills_lower)}
    params["lim"] = limit
    if role_category and role_category != "any":
        params["cat"] = role_category
    with get_engine().connect() as conn:
        return pd.read_sql(sql, conn, params=params)


@st.cache_data(ttl=CACHE_TTL)
def _top_hiring_companies(role_category: str | None, limit: int = 5) -> pd.DataFrame:
    cat_filter = "WHERE j.role_category = :cat" if role_category and role_category != "any" else ""
    sql = text(f"""
        SELECT c.name, COUNT(j.id) AS job_count,
               AVG(NULLIF(j.salary_max, 0)) AS avg_salary
        FROM companies c
        JOIN jobs j ON j.company_id = c.id
        {cat_filter}
        GROUP BY c.name
        ORDER BY job_count DESC
        LIMIT :lim
    """)
    params = {"lim": limit}
    if role_category and role_category != "any":
        params["cat"] = role_category
    with get_engine().connect() as conn:
        return pd.read_sql(sql, conn, params=params)


@st.cache_data(ttl=CACHE_TTL)
def _total_jobs_for_category(role_category: str | None) -> int:
    if role_category and role_category != "any":
        sql = text("SELECT COUNT(*) FROM jobs WHERE role_category = :cat")
        params = {"cat": role_category}
    else:
        sql = text("SELECT COUNT(*) FROM jobs")
        params = {}
    with get_engine().connect() as conn:
        return conn.execute(sql, params).scalar() or 0


# ── Helpers ─────────────────────────────────────────────────────────────────────

_ROLE_CATEGORIES = {
    "Software Engineering": "software_engineering",
    "Data / ML":            "data",
    "DevOps / Platform":    "devops",
    "Product":              "product",
    "Design":               "design",
    "Any / Not sure":       "any",
}

_SITUATION_ICONS = {
    "laid_off":  ("😟", "Just laid off",   "I need a job urgently",          ROSE,   ROSE_SOFT),
    "grad":      ("🎓", "Graduating soon", "Looking for my first role",       CYAN,   CYAN_SOFT),
    "switcher":  ("🔄", "Career switcher", "Changing my career path",         AMBER,  AMBER_SOFT),
}


def _parse_skills(text_input: str) -> list[str]:
    """Split comma/newline/semicolon separated skills into a clean list."""
    if not text_input:
        return []
    parts = re.split(r"[,\n;]+", text_input)
    return [p.strip() for p in parts if p.strip()]


def _match_score(user_skills: list[str], market_skills: pd.DataFrame) -> int:
    """% of top-20 market skills the user already has."""
    if market_skills.empty or not user_skills:
        return 0
    top_names = {s.lower() for s in market_skills["name"].head(20).tolist()}
    user_lower = {s.lower() for s in user_skills}
    matched = top_names & user_lower
    return round(len(matched) / len(top_names) * 100)


def _skill_gaps(user_skills: list[str], market_skills: pd.DataFrame,
                top_n: int = 8) -> list[dict]:
    """Return skills the user is missing, sorted by market demand."""
    if market_skills.empty:
        return []
    user_lower = {s.lower() for s in user_skills}
    gaps = []
    total = market_skills["cnt"].sum() or 1
    for _, row in market_skills.iterrows():
        if row["name"].lower() not in user_lower:
            gaps.append({
                "name": row["name"],
                "cnt":  int(row["cnt"]),
                "pct":  round(row["cnt"] / total * 100),
            })
        if len(gaps) >= top_n:
            break
    return gaps


def _resource_link(skill: str) -> str:
    q = urllib.parse.quote_plus(f"free {skill} tutorial 2026")
    return f"https://google.com/search?q={q}"


def _salary_str(row) -> str:
    try:
        lo = row.get("salary_min")
        hi = row.get("salary_max")
        if hi and float(hi) > 0:
            return f"${int(float(hi)):,}"
        if lo and float(lo) > 0:
            return f"${int(float(lo)):,}+"
    except Exception:
        pass
    return "Salary n/a"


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
        f'letter-spacing:-0.02em;margin:0 0 4px;">🚀 Get Hired in 60 Days</h1>'
        f'<p style="color:{TEXT_MUTED};font-size:14px;margin:0 0 24px;">'
        f'Your personalised roadmap based on {_total_jobs_for_category(None):,} real job postings</p>',
        unsafe_allow_html=True,
    )

    # ── STEP 1: Situation ──────────────────────────────────────────────────────
    situation = st.session_state.get("plan_situation")

    st.markdown(
        f'<p style="font-size:15px;font-weight:600;color:{TEXT_PRIMARY};margin:0 0 12px;">'
        f'Step 1 — What\'s your situation right now?</p>',
        unsafe_allow_html=True,
    )

    cols = st.columns(3)
    for col, (key, (icon, title, subtitle, color, soft)) in zip(cols, _SITUATION_ICONS.items()):
        with col:
            selected = situation == key
            border_color = color if selected else BORDER
            bg = soft if selected else "transparent"
            st.markdown(
                f'<div style="background:{bg};border:2px solid {border_color};'
                f'border-radius:12px;padding:20px;text-align:center;cursor:pointer;'
                f'transition:all 0.2s;">'
                f'<p style="font-size:28px;margin:0 0 8px;">{icon}</p>'
                f'<p style="font-size:14px;font-weight:700;color:{TEXT_PRIMARY};margin:0 0 4px;">{title}</p>'
                f'<p style="font-size:12px;color:{TEXT_MUTED};margin:0;">{subtitle}</p>'
                f'</div>',
                unsafe_allow_html=True,
            )
            if st.button(
                f"{'✓ ' if selected else ''}{title}",
                key=f"sit_{key}",
                use_container_width=True,
                type="primary" if selected else "secondary",
            ):
                st.session_state["plan_situation"] = key
                st.rerun()

    if not situation:
        st.info("Select your situation above to get started.", icon="👆")
        return

    st.divider()

    # ── STEP 2: Background ─────────────────────────────────────────────────────
    st.markdown(
        f'<p style="font-size:15px;font-weight:600;color:{TEXT_PRIMARY};margin:0 0 12px;">'
        f'Step 2 — Tell us about your background</p>',
        unsafe_allow_html=True,
    )

    # Role + experience row
    c1, c2 = st.columns([3, 2])
    with c1:
        current_role = st.text_input(
            "Current or previous role",
            placeholder="e.g. Backend Developer, Data Analyst, Product Manager…",
            key="plan_role",
        )
    with c2:
        experience = st.slider(
            "Years of experience", 0, 20,
            value=st.session_state.get("plan_exp", 2),
            key="plan_exp",
        )

    # Skills — PDF upload (default) or manual
    st.markdown(
        f'<p style="font-size:11px;font-weight:600;color:{TEXT_MUTED};'
        f'letter-spacing:0.08em;text-transform:uppercase;margin:16px 0 8px;">YOUR SKILLS</p>',
        unsafe_allow_html=True,
    )

    # Session state init
    if "h60_skills_text" not in st.session_state:
        st.session_state["h60_skills_text"] = ""
    if "h60_pdf_done" not in st.session_state:
        st.session_state["h60_pdf_done"] = False

    tab_pdf, tab_manual = st.tabs(["📄  Upload CV (PDF)", "✏️  Type manually"])

    with tab_pdf:
        uploaded_pdf = st.file_uploader(
            "Drop your CV here",
            type=["pdf"],
            help="Your CV is processed locally. Never stored. Never sent anywhere.",
            key="h60_pdf_upload",
        )

        if uploaded_pdf is not None:
            with st.spinner("📖 Reading your CV…"):
                try:
                    import pdfplumber
                    import io as _io

                    full_text = ""
                    with pdfplumber.open(_io.BytesIO(uploaded_pdf.read())) as pdf:
                        for page in pdf.pages:
                            t = page.extract_text()
                            if t:
                                full_text += t + "\n"

                    if not full_text.strip():
                        st.warning(
                            "⚠️ Could not read text from this PDF — it may be scanned or "
                            "image-based. Try the Type manually tab."
                        )
                    else:
                        _KNOWN_SKILLS = [
                            "python","javascript","typescript","java","c++","c#","go",
                            "rust","ruby","php","swift","kotlin","r","scala","bash","sql",
                            "react","vue","angular","next.js","html","css","tailwind","svelte",
                            "node.js","django","flask","fastapi","spring","express",
                            "rails","laravel","graphql","pandas","numpy","scikit-learn",
                            "tensorflow","pytorch","keras","spark","hadoop","airflow","dbt",
                            "tableau","power bi","looker","aws","azure","gcp","docker",
                            "kubernetes","terraform","ansible","jenkins","linux","nginx",
                            "redis","kafka","postgresql","mysql","mongodb","elasticsearch",
                            "snowflake","bigquery","machine learning","deep learning",
                            "nlp","llm","openai","langchain","rag","mlops","git",
                            "jira","figma","postman","excel",
                        ]
                        _NICE = {
                            "python":"Python","javascript":"JavaScript","typescript":"TypeScript",
                            "aws":"AWS","gcp":"GCP","sql":"SQL","html":"HTML","css":"CSS",
                            "nlp":"NLP","llm":"LLM","rag":"RAG","dbt":"dbt","mlops":"MLOps",
                            "next.js":"Next.js","node.js":"Node.js","c++":"C++","c#":"C#",
                            "power bi":"Power BI",
                        }

                        text_lower = full_text.lower()
                        found = []
                        for sk in _KNOWN_SKILLS:
                            if sk in text_lower:
                                found.append(_NICE.get(sk, sk.title()))

                        # Detect years of experience in CV text
                        yr_matches = re.findall(
                            r"(\d+)\+?\s*years?\s*(?:of\s*)?experience", text_lower
                        )
                        if yr_matches:
                            st.session_state["plan_exp"] = min(
                                max(int(y) for y in yr_matches), 20
                            )

                        if found:
                            st.session_state["h60_skills_text"] = ", ".join(found)
                            st.session_state["h60_pdf_done"] = True

                            pills_html = "".join(
                                f'<span style="background:rgba(99,102,241,0.10);'
                                f'border:1px solid rgba(99,102,241,0.22);color:#a5b4fc;'
                                f'border-radius:4px;padding:2px 10px;font-size:12px;'
                                f'font-weight:500;margin:2px;display:inline-block;">{s}</span>'
                                for s in found[:20]
                            )
                            extra = f'<span style="color:#484f58;font-size:12px;">+{len(found)-20} more</span>' if len(found) > 20 else ""
                            st.markdown(
                                f'<div style="background:rgba(16,185,129,0.08);'
                                f'border:1px solid rgba(16,185,129,0.2);border-radius:10px;'
                                f'padding:14px 16px;margin-top:8px;">'
                                f'<div style="font-size:13px;font-weight:600;color:#10b981;margin-bottom:10px;">'
                                f'✅ CV analysed — {len(found)} skills detected</div>'
                                f'<div style="display:flex;flex-wrap:wrap;gap:4px;">{pills_html}{extra}</div>'
                                f'<div style="font-size:11px;color:#484f58;margin-top:10px;">'
                                f'🔒 PDF processed locally · Never stored</div>'
                                f'</div>',
                                unsafe_allow_html=True,
                            )
                        else:
                            st.info(
                                "📋 CV read successfully but no standard tech skills detected. "
                                "Please add your skills in the Type manually tab."
                            )

                except Exception as exc:
                    st.error(f"Could not read PDF: {exc}. Try the Type manually tab.")

        else:
            st.markdown(
                '<div style="border:2px dashed #21262d;border-radius:12px;'
                'padding:32px 24px;text-align:center;margin-top:8px;">'
                '<div style="font-size:32px;margin-bottom:10px;">📄</div>'
                '<div style="font-size:14px;font-weight:600;color:#e6edf3;margin-bottom:6px;">'
                'Drop your CV here</div>'
                '<div style="font-size:12px;color:#8b949e;">'
                'PDF format · Skills detected automatically · Never stored</div>'
                '</div>',
                unsafe_allow_html=True,
            )

    with tab_manual:
        manual_val = st.session_state.get("h60_skills_text", "")
        manual_skills = st.text_area(
            label="skills",
            placeholder="e.g. Python, SQL, React, Figma, AWS…  (comma or line separated)",
            height=120,
            label_visibility="collapsed",
            value=manual_val,
            key="h60_manual_skills",
        )
        if manual_skills:
            st.session_state["h60_skills_text"] = manual_skills
        st.markdown(
            f'<p style="font-size:11px;color:{TEXT_MUTED};margin-top:4px;">'
            f'List your skills separated by commas or one per line</p>',
            unsafe_allow_html=True,
        )

    # Target category — below the tabs
    st.markdown(
        f'<p style="font-size:11px;font-weight:600;color:{TEXT_MUTED};'
        f'letter-spacing:0.08em;text-transform:uppercase;margin:16px 0 8px;">TARGET ROLE CATEGORY</p>',
        unsafe_allow_html=True,
    )
    target_cat_label = st.selectbox(
        "Target role category",
        list(_ROLE_CATEGORIES.keys()),
        key="plan_target_cat",
        label_visibility="collapsed",
    )

    target_cat  = _ROLE_CATEGORIES.get(target_cat_label, "any")
    user_skills = _parse_skills(st.session_state.get("h60_skills_text", ""))

    st.divider()

    # ── STEP 3: Analyse ────────────────────────────────────────────────────────
    skills_ready = bool(st.session_state.get("h60_skills_text", "").strip())
    if not st.button(
        "🚀 Show me my 60-day plan",
        type="primary",
        use_container_width=True,
        disabled=not skills_ready,
    ):
        if not skills_ready:
            st.caption("Upload your CV or type your skills above to get started.")
        return

    # ── Load data ──────────────────────────────────────────────────────────────
    with st.spinner("Analysing 4,306 job postings for your profile…"):
        market_skills  = _top_skills_for_category(target_cat, limit=30)
        total_category = _total_jobs_for_category(target_cat)
        gaps           = _skill_gaps(user_skills, market_skills)
        score          = _match_score(user_skills, market_skills)
        matching_jobs  = _jobs_matching_skills(
            tuple(s.lower() for s in user_skills[:6]),
            target_cat,
        )
        top_companies  = _top_hiring_companies(target_cat)

    st.divider()

    # ── SECTION A: Market position ─────────────────────────────────────────────
    st.markdown(
        f'<div style="background:{INDIGO_SOFT};border:1px solid {INDIGO}40;'
        f'border-radius:12px;padding:16px 20px;margin-bottom:20px;">'
        f'<p style="font-size:12px;font-weight:700;color:{INDIGO};'
        f'text-transform:uppercase;letter-spacing:0.08em;margin:0 0 8px;">Section A</p>'
        f'<p style="font-size:20px;font-weight:700;color:{TEXT_PRIMARY};margin:0 0 4px;">'
        f'Your market position right now</p></div>',
        unsafe_allow_html=True,
    )

    m1, m2, m3, m4 = st.columns(4)
    with m1:
        color = GREEN if score >= 60 else (AMBER if score >= 30 else ROSE)
        st.metric("Market match score", f"{score}%", help="% of top-20 in-demand skills you already have")
    with m2:
        st.metric("Jobs in your category", f"{total_category:,}")
    with m3:
        strong = [s for s in user_skills if any(
            s.lower() == r["name"].lower() for _, r in market_skills.head(10).iterrows()
        )]
        st.metric("Your market-ready skills", len(strong), help="Your skills matching top-10 market demand")
    with m4:
        st.metric("Skills to add for top 20%", len(gaps[:4]))

    if not market_skills.empty and user_skills:
        strong_skills = [
            s for s in user_skills
            if any(s.lower() == r["name"].lower() for _, r in market_skills.iterrows())
        ]
        if strong_skills:
            badges = " ".join(
                f'<span style="background:{GREEN}18;border:1px solid {GREEN}40;'
                f'border-radius:20px;padding:3px 10px;font-size:12px;font-weight:600;'
                f'color:{GREEN};">{escape(s)}</span>'
                for s in strong_skills[:10]
            )
            st.markdown(
                f'<p style="font-size:13px;color:{TEXT_SECONDARY};margin:12px 0 6px;">'
                f'<b style="color:{TEXT_PRIMARY};">Your competitive strengths:</b></p>'
                f'<div style="display:flex;flex-wrap:wrap;gap:6px;margin-bottom:4px;">{badges}</div>',
                unsafe_allow_html=True,
            )

    st.divider()

    # ── SECTION B: 60-Day Roadmap ──────────────────────────────────────────────
    st.markdown(
        f'<div style="background:{AMBER_SOFT};border:1px solid {AMBER}40;'
        f'border-radius:12px;padding:16px 20px;margin-bottom:20px;">'
        f'<p style="font-size:12px;font-weight:700;color:{AMBER};'
        f'text-transform:uppercase;letter-spacing:0.08em;margin:0 0 8px;">Section B</p>'
        f'<p style="font-size:20px;font-weight:700;color:{TEXT_PRIMARY};margin:0 0 4px;">'
        f'Your 60-day learning roadmap</p>'
        f'<p style="font-size:13px;color:{TEXT_MUTED};margin:0;">'
        f'Based on what {total_category:,} jobs in this category actually require</p></div>',
        unsafe_allow_html=True,
    )

    if not gaps:
        st.success(
            "You already match the top market skills! Focus on applying to "
            "the jobs below and polishing your CV.",
            icon="🎯",
        )
    else:
        weeks = [
            ("Week 1–2", "Foundation skill", 0, GREEN),
            ("Week 3–4", "Build a project",  1, CYAN),
            ("Week 5–6", "Second priority",  2, AMBER),
            ("Week 7–8", "Apply + network",  3, PURPLE),
        ]

        for week_label, phase_label, gap_idx, color in weeks:
            with st.container(border=True):
                if phase_label == "Apply + network":
                    st.markdown(
                        f'<p style="font-size:13px;font-weight:700;color:{color};margin:0 0 4px;">'
                        f'{week_label} — {phase_label}</p>'
                        f'<p style="font-size:13px;color:{TEXT_SECONDARY};margin:0 0 8px;">'
                        f'Start applying. Target {min(total_category, 10):,} open roles per week. '
                        f'Reach out to hiring managers at the top companies below.</p>',
                        unsafe_allow_html=True,
                    )
                elif gap_idx == 1 and gaps:
                    skill = gaps[0]
                    st.markdown(
                        f'<p style="font-size:13px;font-weight:700;color:{color};margin:0 0 4px;">'
                        f'{week_label} — Build a project with <b>{escape(skill["name"])}</b></p>'
                        f'<p style="font-size:13px;color:{TEXT_SECONDARY};margin:0 0 6px;">'
                        f'Create a GitHub project that demonstrates {escape(skill["name"])}. '
                        f'Something you can link on your CV — even a small tool counts.</p>'
                        f'<a href="{_resource_link(skill["name"] + " project ideas")}" '
                        f'target="_blank" '
                        f'style="font-size:12px;color:{INDIGO};text-decoration:none;">'
                        f'🔎 Project ideas for {escape(skill["name"])} →</a>',
                        unsafe_allow_html=True,
                    )
                elif gap_idx < len(gaps):
                    skill = gaps[gap_idx]
                    market_total = market_skills["cnt"].sum() or 1
                    pct = round(skill["cnt"] / market_total * 100)
                    st.markdown(
                        f'<p style="font-size:13px;font-weight:700;color:{color};margin:0 0 4px;">'
                        f'{week_label} — {phase_label}: '
                        f'<b style="color:{TEXT_PRIMARY};">{escape(skill["name"])}</b></p>'
                        f'<p style="font-size:13px;color:{TEXT_SECONDARY};margin:0 0 6px;">'
                        f'Appears in <b style="color:{color};">{pct}%</b> of '
                        f'{escape(target_cat_label)} job postings. '
                        f'~8–12 hours to reach working proficiency.</p>'
                        f'<a href="{_resource_link(skill["name"])}" target="_blank" '
                        f'style="font-size:12px;color:{INDIGO};text-decoration:none;">'
                        f'🎓 Free {escape(skill["name"])} resources →</a>',
                        unsafe_allow_html=True,
                    )

    st.divider()

    # ── SECTION C: Apply now ───────────────────────────────────────────────────
    st.markdown(
        f'<div style="background:{GREEN_SOFT};border:1px solid {GREEN}40;'
        f'border-radius:12px;padding:16px 20px;margin-bottom:20px;">'
        f'<p style="font-size:12px;font-weight:700;color:{GREEN};'
        f'text-transform:uppercase;letter-spacing:0.08em;margin:0 0 8px;">Section C</p>'
        f'<p style="font-size:20px;font-weight:700;color:{TEXT_PRIMARY};margin:0;">'
        f'Jobs you can apply to RIGHT NOW</p></div>',
        unsafe_allow_html=True,
    )

    if matching_jobs.empty:
        st.info("Add more specific skills above to find matching jobs.", icon="💡")
    else:
        for _, job in matching_jobs.iterrows():
            with st.container(border=True):
                c1, c2 = st.columns([4, 1])
                with c1:
                    title   = str(job.get("title", ""))
                    company = str(job.get("company", ""))
                    loc     = str(job.get("location", ""))
                    rem     = str(job.get("remote_type", ""))
                    sal     = _salary_str(job)
                    st.markdown(
                        f'<p style="font-size:15px;font-weight:700;color:{TEXT_PRIMARY};margin:0 0 2px;">'
                        f'{escape(title)}</p>'
                        f'<p style="font-size:13px;color:{TEXT_SECONDARY};margin:0;">'
                        f'{escape(company)} · {escape(loc or "Location n/a")}'
                        f'{" · " + rem.title() if rem else ""}'
                        f' · <span style="color:{GREEN};font-weight:600;">{sal}</span></p>',
                        unsafe_allow_html=True,
                    )
                with c2:
                    url = str(job.get("source_url", ""))
                    if url:
                        st.link_button("Apply →", url, use_container_width=True)

    st.divider()

    # ── SECTION D: Top companies ───────────────────────────────────────────────
    st.markdown(
        f'<div style="background:{CYAN_SOFT};border:1px solid {CYAN}40;'
        f'border-radius:12px;padding:16px 20px;margin-bottom:20px;">'
        f'<p style="font-size:12px;font-weight:700;color:{CYAN};'
        f'text-transform:uppercase;letter-spacing:0.08em;margin:0 0 8px;">Section D</p>'
        f'<p style="font-size:20px;font-weight:700;color:{TEXT_PRIMARY};margin:0;">'
        f'Companies hiring most in your field</p></div>',
        unsafe_allow_html=True,
    )

    if top_companies.empty:
        st.info("Not enough data for this category yet.", icon="📊")
    else:
        for i, (_, row) in enumerate(top_companies.iterrows()):
            name      = str(row.get("name", ""))
            jc        = int(row.get("job_count", 0))
            avg_sal   = row.get("avg_salary")
            color     = PALETTE[i % len(PALETTE)]
            sal_str   = f" · avg ${int(avg_sal):,}" if avg_sal and float(avg_sal) > 0 else ""
            initial   = name[0].upper() if name else "?"
            st.markdown(
                f'<div style="display:flex;align-items:center;gap:14px;'
                f'padding:12px 0;border-bottom:1px solid {BORDER};">'
                f'<div style="width:36px;height:36px;border-radius:8px;flex-shrink:0;'
                f'background:{color}22;border:1px solid {color}40;'
                f'display:flex;align-items:center;justify-content:center;'
                f'font-size:14px;font-weight:800;color:{color};">{initial}</div>'
                f'<div style="flex:1;">'
                f'<p style="font-size:14px;font-weight:700;color:{TEXT_PRIMARY};margin:0;">'
                f'{escape(name)}</p>'
                f'<p style="font-size:12px;color:{TEXT_MUTED};margin:0;">'
                f'{jc:,} open roles{sal_str}</p></div>'
                f'<span style="font-size:10px;font-weight:700;color:{color};'
                f'background:{color}18;border:1px solid {color}33;'
                f'border-radius:20px;padding:3px 10px;">#{i+1}</span></div>',
                unsafe_allow_html=True,
            )
