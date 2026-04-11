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
    ai_radar, ask, browse_jobs, career_intelligence, companies, company_profile,
    data_status, digest, hired_60_days, overview,
    salary, saved_jobs, search, skills, trends, weekly_report,
)
from jobeai.dashboard.theme import (
    AMBER, BG, BORDER, BORDER_ACT, CARD, CYAN, DESIGN_CSS, COMPONENT_CSS,
    GREEN, INDIGO, PURPLE,
    TEXT_MUTED, TEXT_PRIMARY, TEXT_SECONDARY,
)

st.set_page_config(
    page_title="JobeAI — For Junior Tech Candidates",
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
                    <p style="font-size:20px;font-weight:800;color:{TEXT_PRIMARY};
                               margin:0;letter-spacing:-0.03em;">JobeAI</p>
                    <p style="font-size:11px;color:{TEXT_MUTED};margin:2px 0 0;">
                        Junior Dev Career Navigator</p>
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
            st.Page(search.render,              title="Search",                 icon="🔍", default=True, url_path="search"),
        ],
        "🎯 Your Career": [
            st.Page(career_intelligence.render, title="My Targeting Brief",     icon="🎯", url_path="career"),
            st.Page(hired_60_days.render,       title="My 60-Day Plan",         icon="🚀", url_path="hired-60-days"),
            st.Page(salary.render,              title="Salary Reality Check",   icon="💰", url_path="salary"),
        ],
        "📊 The Market": [
            st.Page(skills.render,              title="What's Being Hired",     icon="🔧", url_path="skills"),
            st.Page(overview.render,            title="Market Pulse",           icon="📊", url_path="overview"),
            st.Page(trends.render,              title="Hiring Trends",          icon="📈", url_path="trends"),
            st.Page(companies.render,           title="Where to Apply",         icon="🏢", url_path="companies"),
        ],
        "📋 Jobs": [
            st.Page(browse_jobs.render,         title="Browse All Jobs",        icon="📋", url_path="browse"),
            st.Page(saved_jobs.render,          title="My Saved Jobs",          icon="🔖", url_path="saved"),
        ],
        "💬 AI Tools": [
            st.Page(ask.render,                 title="Ask the Market",         icon="💬", url_path="ask"),
            st.Page(ai_radar.render,            title="AI Job Risk Tracker",    icon="🤖", url_path="ai-radar"),
        ],
        "📰 More": [
            st.Page(weekly_report.render,       title="This Week's Market",     icon="📰", url_path="weekly-report"),
            st.Page(digest.render,              title="Market Digest",          icon="📬", url_path="digest"),
            st.Page(company_profile.render,     title="Company Deep Dive",      icon="🔎", url_path="company"),
            st.Page(data_status.render,         title="Data Status",            icon="⚙️", url_path="data-status"),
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

# ── Sidebar personalized callout (reads from skill_gap / coach session state) ──
with st.sidebar:
    _user_role    = st.session_state.get("user_role")
    _top_gap      = st.session_state.get("top_gap_skill")
    _user_sen     = st.session_state.get("user_seniority")
    _top_matches  = st.session_state.get("coach_top_matches")
    _saved_count  = len(st.session_state.get("saved_jobs", {}))

    if _user_role or _top_gap or _saved_count:
        lines = []
        if _user_sen:
            lines.append(
                f'<span style="font-size:12px;font-weight:600;color:#818cf8;">'
                f'{_user_sen.title()}</span>'
            )
        if _user_role:
            lines.append(
                f'<span style="font-size:11px;color:#8b949e;">{_user_role}</span>'
            )
        if _top_gap:
            lines.append(
                f'<span style="font-size:11px;color:#8b949e;">Gap: '
                f'<b style="color:#10b981;">{_top_gap}</b></span>'
            )
        if _top_matches:
            best = _top_matches[0]
            lines.append(
                f'<span style="font-size:11px;color:#8b949e;">Top match: '
                f'<b style="color:#e6edf3;">{best["title"][:28]}</b></span>'
            )
        if _saved_count:
            lines.append(
                f'<span style="font-size:11px;color:#8b949e;">'
                f'🔖 {_saved_count} saved job{"s" if _saved_count != 1 else ""}</span>'
            )

        st.markdown(
            '<div style="background:rgba(99,102,241,0.06);'
            'border:1px solid rgba(99,102,241,0.18);border-radius:10px;'
            'padding:10px 14px;margin-bottom:16px;">'
            '<p style="font-size:10px;font-weight:700;color:#484f58;'
            'text-transform:uppercase;letter-spacing:0.08em;margin:0 0 6px;">Your profile</p>'
            + "".join(f"<div>{ln}</div>" for ln in lines)
            + '</div>',
            unsafe_allow_html=True,
        )

# ── Design system CSS (new classes) ──────────────────────────────────────────
st.markdown(DESIGN_CSS, unsafe_allow_html=True)

# ── Component CSS (new card/hero/skill components) ────────────────────────────
st.markdown(COMPONENT_CSS, unsafe_allow_html=True)

# ── Global CSS ────────────────────────────────────────────────────────────────
st.markdown(f"""
<style>
  /* ── Google Inter + Space Grotesk + JetBrains Mono fonts ── */
  @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Space+Grotesk:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500;600;700&display=swap');

  /* ── Reset + Base ── */
  html, body, .stApp {{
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

  /* ── Buttons ── */
  .stButton > button {{
    background: rgba(99,102,241,0.12) !important;
    border: 1px solid rgba(99,102,241,0.28) !important;
    color: #a5b4fc !important;
    border-radius: 8px !important;
    font-weight: 600 !important;
    font-size: 13px !important;
    transition: all 0.15s ease !important;
  }}
  .stButton > button:hover {{
    background: rgba(99,102,241,0.22) !important;
    border-color: {INDIGO} !important;
    color: #c7d2fe !important;
  }}
  .stButton > button[kind="primary"] {{
    background: {INDIGO} !important;
    border-color: {INDIGO} !important;
    color: white !important;
  }}
  .stButton > button[kind="primary"]:hover {{
    background: #4f46e5 !important;
    border-color: #4f46e5 !important;
  }}

  /* ── File uploader ── */
  [data-testid="stFileUploader"] {{
    background: #0d1117 !important;
    border: 2px dashed #30363d !important;
    border-radius: 12px !important;
  }}
  [data-testid="stFileUploader"]:hover {{
    border-color: {INDIGO} !important;
  }}

  /* ── Slider ── */
  [data-testid="stSlider"] [role="slider"] {{
    background: {INDIGO} !important;
    border-color: {INDIGO} !important;
  }}

  /* ── Scrollbar ── */
  ::-webkit-scrollbar {{ width: 6px; height: 6px; }}
  ::-webkit-scrollbar-track {{ background: #0d1117; }}
  ::-webkit-scrollbar-thumb {{
    background: #30363d;
    border-radius: 3px;
  }}
  ::-webkit-scrollbar-thumb:hover {{ background: #484f58; }}

  /* ── Pulse animation for live indicators ── */
  @keyframes pulse {{
    0%, 100% {{ opacity: 1; }}
    50%       {{ opacity: 0.4; }}
  }}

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

  /* ── Job cards (st.container border=True) ── */
  [data-testid="stVerticalBlockBorderWrapper"] {{
    background: {CARD} !important;
    border: 1px solid {BORDER} !important;
    border-radius: 12px !important;
    overflow: hidden !important;
    padding: 0 !important;
    margin-bottom: 10px !important;
    transition: border-color 0.2s;
  }}
  [data-testid="stVerticalBlockBorderWrapper"]:hover {{
    border-color: {BORDER_ACT} !important;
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


# ── Onboarding welcome banner (non-blocking, shown inline above page) ──────────
def _show_welcome_banner() -> None:
    """Show a slim dismissible banner on first visit — no blocking dialog."""
    col_msg, col_btn = st.columns([8, 1])
    with col_msg:
        st.info(
            "**New here?** → Start with **[My Targeting Brief](/career)** — "
            "see exactly which skills to build and where to apply, based on 23,884 live job postings.",
            icon="🎯",
        )
    with col_btn:
        if st.button("✕", key="dismiss_welcome", help="Dismiss"):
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

        st.markdown(
            f"""
            <div style="background:#161b22;border:1px solid #21262d;
                         border-radius:10px;padding:14px 16px;margin:4px 0 8px;">
                <div style="display:flex;align-items:center;gap:6px;margin-bottom:12px;">
                    <div style="width:7px;height:7px;background:#10b981;border-radius:50%;
                                animation:pulse 2s infinite;flex-shrink:0;"></div>
                    <span style="font-size:11px;color:#10b981;font-weight:600;">Live data</span>
                    <span style="font-size:11px;color:#484f58;margin-left:4px;">· {last_run}</span>
                </div>
                <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;">
                    <div>
                        <div style="font-size:18px;font-weight:700;color:#e6edf3;
                                     font-variant-numeric:tabular-nums;">{m['total_jobs']:,}</div>
                        <div style="font-size:10px;color:#484f58;margin-top:1px;">jobs indexed</div>
                    </div>
                    <div>
                        <div style="font-size:18px;font-weight:700;color:#e6edf3;
                                     font-variant-numeric:tabular-nums;">{m['total_companies']:,}</div>
                        <div style="font-size:10px;color:#484f58;margin-top:1px;">companies</div>
                    </div>
                    <div>
                        <div style="font-size:18px;font-weight:700;color:#e6edf3;
                                     font-variant-numeric:tabular-nums;">{n_skills:,}</div>
                        <div style="font-size:10px;color:#484f58;margin-top:1px;">skills tracked</div>
                    </div>
                    <div>
                        <div style="font-size:18px;font-weight:700;color:#10b981;">100%</div>
                        <div style="font-size:10px;color:#484f58;margin-top:1px;">AI extracted</div>
                    </div>
                </div>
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
        f'Sources: Adzuna · Remotive · The Muse · Reed · Arbeitnow · RemoteOK · Himalayas · Greenhouse</p>'
        f'<p style="font-size:11px;color:{TEXT_MUTED};margin:4px 0 0;">'
        f'© 2026 Ilay Vertman &nbsp;·&nbsp; <span style="color:{BORDER_ACT};">v1.2</span></p>'
        f'<p style="font-size:11px;margin:5px 0 0;">'
        f'<a href="https://github.com/ilayvertman/JobeAI-" target="_blank" '
        f'style="color:{INDIGO};text-decoration:none;">GitHub →</a></p>'
        f'</div>',
        unsafe_allow_html=True,
    )

# ── Notification banner — new jobs this week ───────────────────────────────
@st.cache_data(ttl=300)
def _notification_data() -> dict | None:
    """Return banner payload or None if nothing notable."""
    from jobeai.db.session import get_engine
    from sqlalchemy import text as _text
    try:
        sql = _text("""
            SELECT
                COUNT(*)                          AS new_jobs,
                (SELECT c.name
                 FROM jobs j2 JOIN companies c ON j2.company_id = c.id
                 WHERE j2.collected_at >= NOW() - INTERVAL '7 days'
                 GROUP BY c.name ORDER BY COUNT(*) DESC LIMIT 1
                ) AS top_company,
                (SELECT s.name
                 FROM jobs j3
                 JOIN job_skills js ON js.job_id = j3.id
                 JOIN skills s     ON js.skill_id = s.id
                 WHERE j3.collected_at >= NOW() - INTERVAL '7 days'
                 GROUP BY s.name ORDER BY COUNT(*) DESC LIMIT 1
                ) AS top_skill
            FROM jobs
            WHERE collected_at >= NOW() - INTERVAL '7 days'
        """)
        with get_engine().connect() as conn:
            row = conn.execute(sql).mappings().one()
        new_jobs = int(row["new_jobs"])
        if new_jobs == 0:
            return None
        return {
            "new_jobs":   new_jobs,
            "top_company": row["top_company"] or "",
            "top_skill":   row["top_skill"]   or "",
        }
    except Exception:
        return None


if not st.session_state.get("banner_dismissed"):
    banner = _notification_data()
    if banner and banner["new_jobs"] > 0:
        parts = [f"**{banner['new_jobs']:,} new jobs** added in the last 7 days"]
        if banner["top_company"]:
            parts.append(f"top recruiter: **{banner['top_company']}**")
        if banner["top_skill"]:
            parts.append(f"most-wanted skill: **{banner['top_skill']}**")
        msg = "  ·  ".join(parts)

        banner_col, dismiss_col = st.columns([10, 1])
        with banner_col:
            st.info(msg, icon="📡")
        with dismiss_col:
            if st.button("✕", key="dismiss_banner", help="Dismiss"):
                st.session_state["banner_dismissed"] = True
                st.rerun()


# ── Welcome banner (first visit only, shown above page content) ───────────────
if not st.session_state.get("onboarded"):
    _show_welcome_banner()

# ── Route ─────────────────────────────────────────────────────────────────────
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
