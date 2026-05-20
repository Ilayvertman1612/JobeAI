"""
JobeAI Dashboard — entry point.

Sidebar navigation (9 pages) — see PAGES dict for canonical order.
"""

# ── 1. Module docstring / 2. Imports ────────────────────────────
import os

from dotenv import load_dotenv

load_dotenv()

import streamlit as st

from jobeai.dashboard.pages import (
    ats_helper,
    browse_jobs,
    career_intelligence,
    companies,
    company_portal,
    market_intelligence,
    overview,
    salary,
    saved_jobs,
    skill_advisor,
)
from jobeai.dashboard.theme import GLOBAL_CSS

# ── 3. GLOBAL_CSS ─────────────────────────
# Imported from `jobeai.dashboard.theme` as single source of truth.

# ── Session-state defaults ─────────────────
if "saved_jobs" not in st.session_state:
    st.session_state["saved_jobs"] = {}
if "search_history" not in st.session_state:
    st.session_state["search_history"] = []

# ── 4. Page imports ───────────────────────
# Imported above from `jobeai.dashboard.pages`.

# ── 5. PAGES dict ─────────────────────────
PAGES = {
    "📊  Market Pulse":        overview.render,
    "📡  Market Intelligence": market_intelligence.render,
    "💰  Salary Intel":        salary.render,
    "🏢  Company Intel":       companies.render,
    "📋  Beat the ATS":        ats_helper.render,
    "🎯  Skill Gap Advisor":   skill_advisor.render,
    "🔍  Find My Jobs":        browse_jobs.render,
    "🎯  My Career Match":     career_intelligence.render,
    "🔖  Saved Jobs":          saved_jobs.render,
    "🏭  For Companies":       company_portal.render,
}

# ── 6. App config ─────────────────────────
st.set_page_config(
    page_title="JobeAI — Job Market Intelligence",
    page_icon="💼",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── 7. CSS injection ──────────────────────
st.markdown(GLOBAL_CSS, unsafe_allow_html=True)

# ── 8. pending_nav application ────────────
if "pending_nav" in st.session_state:
    pending = st.session_state.pop("pending_nav")
    if pending in PAGES:
        st.session_state["main_nav"] = pending

# ── 9. Sidebar ────────────────────────────
with st.sidebar:

    st.markdown(
        '<div style="padding:22px 16px 14px;border-bottom:1px solid #E7E3DC;">'
        '<div style="display:flex;align-items:center;gap:10px;margin-bottom:2px;">'
        '<span style="font-size:20px;">💼</span>'
        '<div>'
        '<div style="font-family:\'Playfair Display\',Georgia,serif;'
        'font-size:19px;font-weight:700;color:#1C1917;letter-spacing:-0.3px;line-height:1.1;">'
        'JobeAI</div>'
        '<div style="font-family:\'DM Mono\',monospace;font-size:8px;color:#A8A29E;font-weight:400;'
        'letter-spacing:0.14em;text-transform:uppercase;margin-top:2px;">'
        'MARKET INTELLIGENCE</div>'
        '</div></div>'
        '<div style="margin-top:10px;height:1px;background:linear-gradient(90deg,#C8102E 32px,#E7E3DC 32px);"></div>'
        '</div>',
        unsafe_allow_html=True,
    )

    try:
        from jobeai.analytics.queries import overview_metrics as _om

        _m = _om()
        _total = int(_m.get("total_jobs", 0))
        st.markdown(
            f"""
            <div class="sb-live">
              <div class="sb-live-top">
                <div class="sb-live-label">JOBS INDEXED</div>
                <div class="sb-live-dot" id="sb-dot"></div>
              </div>
              <div class="sb-live-num" id="sb-n">{_total:,}</div>
              <div class="sb-live-ts" id="sb-ts">Updated just now</div>
            </div>
            <script>
            (function() {{
              var start = Date.now();
              var numEl = document.getElementById('sb-n');
              var tsEl  = document.getElementById('sb-ts');
              function tick() {{
                var mins = Math.floor((Date.now() - start) / 60000);
                if (tsEl) {{
                  tsEl.textContent = mins < 1
                    ? 'Updated just now'
                    : mins === 1
                      ? 'Updated 1 min ago'
                      : 'Updated ' + mins + ' min ago';
                }}
                if (numEl) {{
                  numEl.style.transition = 'opacity 0.4s';
                  numEl.style.opacity = '0.5';
                  setTimeout(function() {{
                    if (numEl) numEl.style.opacity = '1';
                  }}, 500);
                }}
              }}
              setInterval(tick, 30000);
            }})();
            </script>
            """,
            unsafe_allow_html=True,
        )
    except Exception:
        pass

    st.markdown(
        '<div style="font-size:10px;font-weight:700;color:#A8A29E;'
        'letter-spacing:0.12em;text-transform:uppercase;padding:4px 16px 8px;">'
        'Navigation</div>',
        unsafe_allow_html=True,
    )

    st.radio(
        label="nav",
        options=list(PAGES.keys()),
        label_visibility="collapsed",
        key="main_nav",
    )

    _saved_count = len(st.session_state.get("saved_jobs", {}))
    if _saved_count:
        _user_role = st.session_state.get("user_role")
        _top_gap = st.session_state.get("top_gap_skill")
        lines = []
        if _user_role:
            lines.append(
                f'<span style="font-size:11px;color:#78716C;">{_user_role}</span>'
            )
        if _top_gap:
            lines.append(
                f'<span style="font-size:11px;color:#78716C;">Gap: '
                f'<b style="color:#1D6B48;">{_top_gap}</b></span>'
            )
        lines.append(
            f'<span style="font-size:11px;color:#78716C;">'
            f'🔖 {_saved_count} saved job{"s" if _saved_count != 1 else ""}</span>'
        )
        st.markdown(
            '<div style="background:rgba(30,64,175,0.05);'
            'border:1px solid rgba(30,64,175,0.16);border-radius:10px;'
            'padding:10px 14px;margin:12px 16px 0;">'
            '<p style="font-size:10px;font-weight:700;color:#A8A29E;'
            'text-transform:uppercase;letter-spacing:0.08em;margin:0 0 6px;">Your profile</p>'
            + "".join(f"<div>{ln}</div>" for ln in lines)
            + "</div>",
            unsafe_allow_html=True,
        )

    st.markdown('<div style="padding:16px 16px 0;">', unsafe_allow_html=True)
    if st.button("🔄 Refresh data", use_container_width=True):
        st.cache_data.clear()
        st.rerun()
    st.markdown("</div>", unsafe_allow_html=True)

    st.markdown(
        '<div style="padding:20px 16px 16px;border-top:1px solid #E7E3DC;'
        'margin-top:auto;">'
        '<div style="font-family:\'DM Mono\',monospace;font-size:8px;color:#A8A29E;'
        'letter-spacing:0.10em;text-transform:uppercase;">JobeAI v3 · 2026</div>'
        '<div style="font-family:\'DM Mono\',monospace;font-size:8px;color:#D5CFC5;'
        'letter-spacing:0.08em;margin-top:4px;">The market truth. Free. Always.</div>'
        '</div>',
        unsafe_allow_html=True,
    )

if not os.environ.get("DATABASE_URL"):
    st.warning(
        "**Missing environment variables:** DATABASE_URL  \n"
        "Some features will not work until this is set in your `.env` file.",
        icon="⚠️",
    )


def _show_welcome() -> bool:
    """First-visit onboarding gate. Returns True while welcome is displayed."""
    if st.session_state.get("user_type"):
        return False

    st.markdown(
        """
<div style="max-width:640px;margin:60px auto 40px;text-align:center;">
  <div style="font-size:48px;margin-bottom:20px;">💼</div>
  <h1 style="font-family:'Playfair Display',Georgia,serif;font-size:36px;font-weight:800;
      color:#1C1917;letter-spacing:-1px;margin:0 0 14px;line-height:1.15;">
    Welcome to JobeAI
  </h1>
  <p style="font-size:16px;color:#78716C;line-height:1.7;margin:0 0 40px;max-width:480px;
      margin-left:auto;margin-right:auto;">
    Real intelligence from thousands of job postings.
    Tell us what you need and we'll show you exactly where to start.
  </p>
  <p style="font-size:11px;font-weight:700;color:#A8A29E;letter-spacing:0.14em;
      text-transform:uppercase;margin-bottom:24px;">What brings you here today?</p>
</div>
        """,
        unsafe_allow_html=True,
    )

    col1, col2, col3 = st.columns(3, gap="medium")
    cards = [
        {
            "col": col1,
            "icon": "🎯",
            "headline": "I'm looking for a job",
            "subtext": "Upload your CV → get your match score → apply to the right jobs",
            "color": "#1D6B48",
            "bg": "#F0FDF4",
            "border": "#BBF7D0",
            "key": "welcome_job_seeker",
            "utype": "job_seeker",
            "page": "🎯  My Career Match",
            "cta": "Start matching →",
        },
        {
            "col": col2,
            "icon": "📈",
            "headline": "I want to learn skills",
            "subtext": "See what the market demands right now and what each skill pays",
            "color": "#1E40AF",
            "bg": "#EFF6FF",
            "border": "#BFDBFE",
            "key": "welcome_skill_builder",
            "utype": "skill_builder",
            "page": "📡  Market Intelligence",
            "cta": "Explore skills →",
        },
        {
            "col": col3,
            "icon": "📊",
            "headline": "I want market data",
            "subtext": "Thousands of jobs analyzed — salaries, trends, companies, insights",
            "color": "#C8102E",
            "bg": "#FFF5F5",
            "border": "#FEE2E2",
            "key": "welcome_researcher",
            "utype": "researcher",
            "page": "📊  Market Pulse",
            "cta": "See the market →",
        },
    ]

    for c in cards:
        with c["col"]:
            st.markdown(
                f"""
<div style="background:{c['bg']};border:2px solid {c['border']};
    border-top:4px solid {c['color']};border-radius:14px;padding:24px 18px 16px;
    text-align:center;margin-bottom:12px;min-height:200px;">
  <div style="font-size:40px;margin-bottom:14px;line-height:1;">{c['icon']}</div>
  <div style="font-family:'Playfair Display',Georgia,serif;font-size:15px;font-weight:700;
      color:#1C1917;margin-bottom:10px;line-height:1.3;">{c['headline']}</div>
  <div style="font-size:12px;color:#78716C;line-height:1.6;">{c['subtext']}</div>
</div>
                """,
                unsafe_allow_html=True,
            )
            if st.button(c["cta"], key=c["key"], use_container_width=True, type="primary"):
                st.session_state["user_type"] = c["utype"]
                st.session_state["pending_nav"] = c["page"]
                st.rerun()

    st.markdown("<br>", unsafe_allow_html=True)
    _, col_m, _ = st.columns([2, 1, 2])
    with col_m:
        if st.button("Skip — browse everything", key="welcome_skip", use_container_width=True):
            st.session_state["user_type"] = "browser"
            st.rerun()

    return True


# ── 10. Page routing ──────────────────────
if _show_welcome():
    st.stop()

selected = st.session_state.get("main_nav", list(PAGES.keys())[0])
if selected not in PAGES:
    selected = list(PAGES.keys())[0]

try:
    PAGES[selected]()
except Exception as e:
    st.error(f"Page error: {e}")
    import traceback

    st.code(traceback.format_exc())
