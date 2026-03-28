"""
JobeAI Dashboard — entry point.

Run with:
    streamlit run jobeai/dashboard/app.py
"""

# ── MUST be first: load .env into os.environ before any other import ───────────
import os
from dotenv import load_dotenv
load_dotenv()  # reads .env from CWD (project root set by run_dashboard.py)

import streamlit as st

from jobeai.dashboard.pages import (
    browse_jobs, coach, companies, digest, overview,
    salary, saved_jobs, search, skill_gap, skills, trends,
)
from jobeai.dashboard.theme import (
    AMBER, BG, BORDER, BORDER_ACT, CARD, CYAN, GREEN, INDIGO, PURPLE,
    TEXT_MUTED, TEXT_PRIMARY, TEXT_SECONDARY,
)

st.set_page_config(
    page_title="JobeAI — Job Market Intelligence",
    page_icon="💼",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Sidebar: logo — placed before st.navigation() so it appears above the nav ──
with st.sidebar:
    st.markdown(
        f"""
        <div style="padding:4px 0 16px;">
            <div style="display:flex;align-items:center;gap:10px;">
                <div style="width:32px;height:32px;background:linear-gradient(135deg,{INDIGO},{CYAN});
                             border-radius:8px;display:flex;align-items:center;
                             justify-content:center;font-size:16px;">💼</div>
                <div>
                    <p style="font-size:15px;font-weight:700;color:{TEXT_PRIMARY};
                               margin:0;letter-spacing:-0.01em;">JobeAI</p>
                    <p style="font-size:11px;color:{TEXT_MUTED};margin:0;">
                        Job Market Intelligence</p>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

# ── Navigation — called early so pages/ auto-discovery is suppressed ───────────
# Docs: "As soon as any session executes st.navigation, your app will ignore
#        the pages/ directory (across all sessions)."
_pg = st.navigation(
    {
        "🔍 Search": [
            st.Page(search.render,       title="Search",          icon="🔍", default=True),
        ],
        "📊 Analytics": [
            st.Page(overview.render,     title="Overview",        icon="📊"),
            st.Page(salary.render,       title="Salary Insights", icon="💰"),
            st.Page(skills.render,       title="Skills & AI",     icon="🔧"),
            st.Page(trends.render,       title="Market Trends",   icon="📈"),
            st.Page(companies.render,    title="Company Intel",   icon="🏢"),
            st.Page(digest.render,       title="Digest",          icon="📬"),
        ],
        "🧠 AI Tools": [
            st.Page(skill_gap.render,    title="Skill Gap",       icon="🧠"),
            st.Page(coach.render,        title="Career Coach",    icon="🎯"),
        ],
        "📋 Jobs": [
            st.Page(browse_jobs.render,  title="Browse Jobs",     icon="📋"),
            st.Page(saved_jobs.render,   title="Saved Jobs",      icon="🔖"),
        ],
    }
)

# ── Startup env-var check (load_dotenv already ran above) ─────────────────────
_missing_vars = [v for v in ("DATABASE_URL",) if not os.environ.get(v)]
if _missing_vars:
    st.warning(
        f"**Missing environment variables:** {', '.join(_missing_vars)}  \n"
        "Some features will not work until these are set in your `.env` file.",
        icon="⚠️",
    )

# ── Session-state defaults ─────────────────────────────────────────────────────
if "saved_jobs" not in st.session_state:
    st.session_state["saved_jobs"] = {}
if "search_history" not in st.session_state:
    st.session_state["search_history"] = []

# ── Global CSS ────────────────────────────────────────────────────────────────
st.markdown(f"""
<style>
  /* ── Google Inter font ── */
  @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

  /* ── Reset + Base ── */
  html, body, [class*="css"], .stApp {{
    font-family: Inter, -apple-system, BlinkMacSystemFont, sans-serif !important;
    background-color: {BG} !important;
  }}

  /* ── Main content area ── */
  .main .block-container {{
    padding: 1.75rem 2.5rem 3rem !important;
    max-width: 1440px !important;
  }}

  /* ── Sidebar ── */
  [data-testid="stSidebar"] {{
    background: {CARD} !important;
    border-right: 1px solid {BORDER} !important;
  }}
  [data-testid="stSidebar"] .block-container {{
    padding: 1.5rem 1.25rem !important;
  }}

  /* ── Metric cards ── */
  [data-testid="metric-container"] {{
    background: {CARD};
    border: 1px solid {BORDER};
    border-radius: 10px;
    padding: 14px 18px !important;
    transition: border-color 0.2s ease;
  }}
  [data-testid="metric-container"]:hover {{
    border-color: {BORDER_ACT};
  }}
  [data-testid="metric-container"] label {{
    color: {TEXT_MUTED} !important;
    font-size: 10px !important;
    font-weight: 600 !important;
    text-transform: uppercase !important;
    letter-spacing: 0.08em !important;
  }}
  [data-testid="metric-container"] [data-testid="stMetricValue"] {{
    color: {TEXT_PRIMARY} !important;
    font-size: 24px !important;
    font-weight: 700 !important;
    font-variant-numeric: tabular-nums;
    letter-spacing: -0.02em;
  }}
  [data-testid="metric-container"] [data-testid="stMetricDelta"] {{
    font-size: 11px !important;
    font-weight: 500 !important;
  }}

  /* ── Typography ── */
  h1 {{ color: {TEXT_PRIMARY} !important; font-size: 26px !important;
        font-weight: 700 !important; letter-spacing: -0.02em; }}
  h2 {{ color: {TEXT_PRIMARY} !important; font-size: 20px !important;
        font-weight: 600 !important; }}
  h3 {{ color: {TEXT_PRIMARY} !important; font-size: 16px !important;
        font-weight: 600 !important; }}
  p, span, li {{ color: {TEXT_SECONDARY}; }}
  .stCaption, caption {{ color: {TEXT_MUTED} !important; font-size: 12px !important; }}

  /* ── Divider ── */
  hr {{ border: none !important; border-top: 1px solid {BORDER} !important;
       margin: 1.25rem 0 !important; }}

  /* ── Inputs & selects ── */
  [data-testid="stTextInput"] input,
  [data-testid="stSelectbox"] div[data-baseweb="select"] {{
    background: {CARD} !important;
    border-color: {BORDER} !important;
    color: {TEXT_PRIMARY} !important;
    border-radius: 8px !important;
    font-size: 13px !important;
  }}
  [data-testid="stTextInput"] input:focus,
  [data-testid="stSelectbox"] div[data-baseweb="select"]:focus-within {{
    border-color: {INDIGO} !important;
    box-shadow: 0 0 0 2px rgba(99,102,241,0.15) !important;
  }}
  [data-testid="stTextInput"] label,
  [data-testid="stSelectbox"] label,
  [data-testid="stNumberInput"] label {{
    color: {TEXT_MUTED} !important;
    font-size: 11px !important;
    font-weight: 600 !important;
    text-transform: uppercase !important;
    letter-spacing: 0.07em !important;
  }}

  /* ── DataFrame ── */
  [data-testid="stDataFrame"] {{
    border: 1px solid {BORDER} !important;
    border-radius: 10px !important;
    overflow: hidden !important;
  }}

  /* ── Tabs ── */
  [data-testid="stTabs"] [role="tablist"] {{
    border-bottom: 1px solid {BORDER} !important;
    gap: 0 !important;
  }}
  [data-testid="stTabs"] [role="tab"] {{
    color: {TEXT_MUTED} !important;
    font-size: 13px !important;
    font-weight: 500 !important;
    padding: 8px 16px !important;
    border-bottom: 2px solid transparent !important;
    transition: color 0.15s, border-color 0.15s;
  }}
  [data-testid="stTabs"] [role="tab"][aria-selected="true"] {{
    color: {TEXT_PRIMARY} !important;
    border-bottom: 2px solid {INDIGO} !important;
    font-weight: 600 !important;
  }}
  [data-testid="stTabs"] [role="tab"]:hover {{
    color: {TEXT_SECONDARY} !important;
  }}

  /* ── Info / warning / error alerts ── */
  [data-testid="stAlert"] {{
    background: {CARD} !important;
    border: 1px solid {BORDER} !important;
    border-radius: 8px !important;
    font-size: 13px !important;
  }}

  /* ── Plotly charts ── */
  .js-plotly-plot .plotly {{ border-radius: 10px; }}

  /* ── Scrollbar ── */
  ::-webkit-scrollbar {{ width: 6px; height: 6px; }}
  ::-webkit-scrollbar-track {{ background: transparent; }}
  ::-webkit-scrollbar-thumb {{
    background: {BORDER_ACT};
    border-radius: 3px;
  }}
  ::-webkit-scrollbar-thumb:hover {{ background: #52525b; }}

  /* ── Number input ── */
  [data-testid="stNumberInput"] input {{
    background: {CARD} !important;
    border-color: {BORDER} !important;
    color: {TEXT_PRIMARY} !important;
    border-radius: 8px !important;
  }}

  /* ── Expander ── */
  [data-testid="stExpander"] {{
    border: 1px solid {BORDER} !important;
    border-radius: 8px !important;
    background: {CARD} !important;
  }}
  [data-testid="stExpander"] summary {{
    color: {TEXT_SECONDARY} !important;
    font-size: 13px !important;
    font-weight: 500 !important;
  }}

  /* ── Overflow prevention ── */
  .main .block-container {{ overflow-x: hidden; }}
  [data-testid="column"] {{ overflow: hidden; min-width: 0; }}
  [data-testid="metric-container"] {{ overflow: hidden; word-break: break-word; }}
  .js-plotly-plot {{ max-width: 100% !important; }}
  [data-testid="stSidebar"] {{ overflow-y: auto; overflow-x: hidden; }}
  .job-card {{ overflow: hidden; word-wrap: break-word; box-sizing: border-box; width: 100%; }}
  .truncate {{ white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
  div[data-testid="stHorizontalBlock"] > div {{ min-width: 0 !important; flex-shrink: 1; }}
  [data-testid="stDataFrame"] {{ overflow-x: auto; max-width: 100%; }}
</style>
""", unsafe_allow_html=True)

# ── Cached sidebar stats (ttl=60 s) ───────────────────────────────────────────
@st.cache_data(ttl=60)
def _sidebar_stats() -> tuple:
    """Return (last_run, metrics_dict, n_skills, done_pct) — cached 60 s."""
    from jobeai.analytics.queries import (
        extraction_progress, last_collection_time, overview_metrics, skills_count,
    )
    last_run = last_collection_time()
    m        = overview_metrics()
    n_skills = skills_count()
    ext      = extraction_progress()
    done_pct = round(int(ext.get("done", 0)) / max(int(ext.get("total", 1)), 1) * 100)
    return last_run, m, n_skills, done_pct


# ── Onboarding modal ───────────────────────────────────────────────────────────
@st.dialog("Welcome to JobeAI \U0001f4bc", width="large")
def _show_onboarding() -> None:
    st.markdown(
        f"""
        <p style="font-size:15px;color:{TEXT_SECONDARY};line-height:1.7;margin:0 0 20px;">
            JobeAI aggregates thousands of live tech job postings from
            <b style="color:{TEXT_PRIMARY};">Adzuna, Remotive, The Muse,</b> and
            <b style="color:{TEXT_PRIMARY};">Reed</b> — then surfaces market intelligence
            you can actually use.
        </p>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-bottom:24px;">
            {"".join(f'''<div style="background:rgba(255,255,255,0.04);border:1px solid {BORDER};
                border-radius:10px;padding:14px 16px;">
                <p style="font-size:20px;margin:0 0 4px;">{icon}</p>
                <p style="font-size:13px;font-weight:600;color:{TEXT_PRIMARY};margin:0 0 4px;">{title}</p>
                <p style="font-size:12px;color:{TEXT_MUTED};margin:0;">{desc}</p>
            </div>''' for icon, title, desc in [
                ("🔍", "Smart Search", "Find jobs by skill, seniority, salary, or location"),
                ("📊", "Market Overview", "Live stats on hiring trends and top companies"),
                ("💰", "Salary Insights", "Real compensation data with a built-in calculator"),
                ("🔖", "Saved Jobs", "Bookmark roles and export your shortlist to CSV"),
            ])}
        </div>
        """,
        unsafe_allow_html=True,
    )
    c1, c2 = st.columns(2)
    with c1:
        if st.button(
            "\U0001f680  Explore the market", type="primary", use_container_width=True
        ):
            st.session_state["onboarded"] = True
            st.rerun()
    with c2:
        if st.button("Skip for now", use_container_width=True):
            st.session_state["onboarded"] = True
            st.rerun()


# ── Sidebar: refresh + live stats + footer ─────────────────────────────────────
with st.sidebar:
    st.divider()

    if st.button("🔄  Refresh Data", use_container_width=True):
        st.cache_data.clear()
        st.rerun()

    st.divider()

    try:
        last_run, m, n_skills, done_pct = _sidebar_stats()

        def _stat(val: str, label: str, color: str = TEXT_PRIMARY) -> str:
            return (
                f'<div style="flex:1;background:rgba(255,255,255,0.03);'
                f'border:1px solid {BORDER};border-radius:8px;'
                f'padding:8px 10px;text-align:center;">'
                f'<p style="font-size:15px;font-weight:700;color:{color};'
                f'margin:0;font-variant-numeric:tabular-nums;">{val}</p>'
                f'<p style="font-size:9px;color:{TEXT_MUTED};margin:2px 0 0;'
                f'text-transform:uppercase;letter-spacing:0.07em;">{label}</p>'
                f'</div>'
            )

        stats_row1 = (
            _stat(f"{m['total_jobs']:,}",       "Jobs")
            + _stat(f"{m['total_companies']:,}", "Companies", INDIGO)
        )
        stats_row2 = (
            _stat(f"{m.get('us_jobs', 0):,}",   "\U0001f1fa\U0001f1f8 US", CYAN)
            + _stat(f"{m.get('uk_jobs', 0):,}",  "\U0001f1ec\U0001f1e7 UK", GREEN)
        )
        stats_row3 = (
            _stat(f"{n_skills:,}",  "Skills",    AMBER)
            + _stat(f"{done_pct}%", "AI Mapped", PURPLE)
        )

        st.markdown(
            f"""
            <div style="padding:2px 0;">
                <div style="display:flex;align-items:center;gap:6px;margin-bottom:10px;">
                    <span style="width:7px;height:7px;border-radius:50%;
                                 background:{GREEN};display:inline-block;
                                 box-shadow:0 0 6px {GREEN};"></span>
                    <span style="font-size:11px;color:{TEXT_MUTED};">
                        Live &middot; updated {last_run}</span>
                </div>
                <div style="display:flex;gap:6px;margin-bottom:6px;">{stats_row1}</div>
                <div style="display:flex;gap:6px;margin-bottom:6px;">{stats_row2}</div>
                <div style="display:flex;gap:6px;margin-bottom:8px;">{stats_row3}</div>
                <div style="height:4px;background:{BORDER};border-radius:2px;">
                    <div style="height:4px;width:{done_pct}%;background:#a855f7;
                                border-radius:2px;" title="{done_pct}% AI-extracted"></div>
                </div>
                <p style="font-size:10px;color:{TEXT_MUTED};margin:4px 0 0;
                           text-align:right;">{done_pct}% AI-extracted</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
    except Exception:
        st.markdown(
            f'<p style="font-size:12px;color:{TEXT_MUTED};">\u26a0 Database offline</p>',
            unsafe_allow_html=True,
        )

    st.markdown(
        f'<div style="margin-top:12px;padding-top:12px;border-top:1px solid {BORDER};">'
        f'<p style="font-size:11px;color:{TEXT_MUTED};margin:0;">'
        f'Sources: Adzuna · Remotive · The Muse · Reed</p>'
        f'<p style="font-size:11px;color:{TEXT_MUTED};margin:4px 0 0;">'
        f'© 2025 JobeAI &nbsp;·&nbsp; <span style="color:{BORDER_ACT};">v1.0.0</span></p>'
        f'</div>',
        unsafe_allow_html=True,
    )

# ── Onboarding (first visit only) ─────────────────────────────────────────────
if not st.session_state.get("onboarded"):
    _show_onboarding()

# ── Route ──────────────────────────────────────────────────────────────────────
try:
    _pg.run()
except Exception as _page_exc:
    st.error(f"Page failed to load: {_page_exc}", icon="❌")
    with st.expander("Technical details"):
        import traceback
        st.code(traceback.format_exc())
    if st.button("🔄 Reload page"):
        st.cache_data.clear()
        st.rerun()
