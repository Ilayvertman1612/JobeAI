"""
JobeAI Intelligence Search — command-bar driven search experience.

Layout (when query is active):
  ┌────────────────────────────────────────────────────────┐
  │  ⌘  [  Search anything...                          ⏎ ] │  ← command bar
  │     Searching for: ⚡ Python  🎯 Senior  💰 $150k      │  ← parsed tokens
  │     Related: [Python jobs] [AWS demand] [Companies]    │  ← suggestions
  └────────────────────────────────────────────────────────┘
  ┌──────────────────┬─────────────────────────────────────┐
  │  42 results      │  Job cards                          │
  │                  │                                     │
  │  TOP COMPANIES   │  ┌────────────────────────────┐     │
  │  • Stripe  12    │  │ Senior Python Engineer      │     │
  │  • Google   8    │  │ Stripe · Remote · $180k     │     │
  │                  │  └────────────────────────────┘     │
  │  SENIORITY       │  ...more cards                      │
  │  • senior  45    │                                     │
  │                  │                                     │
  │  SALARY SIGNAL   │                                     │
  │  Avg: $120k      │                                     │
  │  Max: $220k      │                                     │
  └──────────────────┴─────────────────────────────────────┘
"""

import math
import re
from typing import Optional

import pandas as pd
import streamlit as st
from markupsafe import escape

from jobeai.analytics import queries
from jobeai.analytics.search_engine import (
    ParsedQuery,
    execute_search,
    get_suggestions,
    parse_query,
)
from jobeai.dashboard.theme import (
    AMBER, BORDER, BORDER_ACT, CARD, CARD_HOVER, CYAN, GREEN, INDIGO,
    INDIGO_SOFT, PURPLE, ROSE, SENIORITY_COLORS, REMOTE_COLORS,
    TEXT_MUTED, TEXT_PRIMARY, TEXT_SECONDARY,
)

PAGE_SIZE = 20
CACHE_TTL = 300

# Session key for the main search text input widget
_SEARCH_KEY  = "jobeai_search_input"
# Staging key used by quick-search buttons to pre-fill _SEARCH_KEY before
# the widget renders (direct write after widget creation is banned in Streamlit ≥1.38)
_PENDING_KEY = "jobeai_pending_search"


# ── Data ──────────────────────────────────────────────────────────────────────

@st.cache_data(ttl=CACHE_TTL)
def _load_jobs() -> pd.DataFrame:
    return queries.browse_jobs()


# ── CSS injection ─────────────────────────────────────────────────────────────

def _inject_css() -> None:
    st.markdown(f"""
<style>
/* ── Command bar ── */
.cmd-wrap [data-testid="stTextInput"] {{
    position: relative;
}}
.cmd-wrap [data-testid="stTextInput"] input {{
    font-size: 18px !important;
    padding: 0 24px 0 52px !important;
    height: 66px !important;
    background: {CARD} !important;
    border: 1.5px solid {BORDER_ACT} !important;
    border-radius: 16px !important;
    color: {TEXT_PRIMARY} !important;
    letter-spacing: -0.01em;
    transition: border-color 0.15s, box-shadow 0.18s;
    caret-color: {INDIGO};
}}
.cmd-wrap [data-testid="stTextInput"] input:focus {{
    border-color: {INDIGO} !important;
    box-shadow: 0 0 0 4px rgba(99,102,241,0.14),
                0 4px 24px rgba(0,0,0,0.35) !important;
    outline: none !important;
}}
.cmd-wrap [data-testid="stTextInput"] input::placeholder {{
    color: {TEXT_MUTED} !important;
    font-size: 16px !important;
    font-style: normal;
}}

/* ── Quick-search / suggestion buttons ── */
.search-btn {{
    display: inline-flex;
    align-items: center;
    gap: 6px;
    font-size: 13px !important;
    font-weight: 500 !important;
    color: {TEXT_SECONDARY} !important;
    background: rgba(255,255,255,0.04) !important;
    border: 1px solid {BORDER} !important;
    border-radius: 8px !important;
    padding: 7px 14px !important;
    cursor: pointer;
    white-space: nowrap;
    transition: background 0.15s, border-color 0.15s, color 0.15s;
}}
.search-btn:hover {{
    background: {INDIGO_SOFT} !important;
    border-color: rgba(99,102,241,0.4) !important;
    color: {TEXT_PRIMARY} !important;
}}

/* Override Streamlit button style inside search suggestions */
div[data-testid="stHorizontalBlock"] button[kind="secondary"] {{
    background: rgba(255,255,255,0.04) !important;
    border: 1px solid {BORDER} !important;
    color: {TEXT_SECONDARY} !important;
    border-radius: 8px !important;
    font-size: 13px !important;
    font-weight: 500 !important;
    transition: all 0.15s;
}}
div[data-testid="stHorizontalBlock"] button[kind="secondary"]:hover {{
    background: rgba(99,102,241,0.1) !important;
    border-color: rgba(99,102,241,0.4) !important;
    color: {TEXT_PRIMARY} !important;
}}

/* ── Facet sidebar ── */
.facet-block {{
    margin-bottom: 22px;
}}
.facet-heading {{
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 0.12em;
    text-transform: uppercase;
    color: {TEXT_MUTED};
    margin: 0 0 10px;
    font-family: Inter, sans-serif;
}}
.facet-row {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding: 7px 0;
    border-bottom: 1px solid {BORDER};
}}
.facet-label {{
    font-size: 13px;
    color: {TEXT_SECONDARY};
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    max-width: 160px;
}}
.facet-count {{
    font-size: 12px;
    font-weight: 600;
    border-radius: 4px;
    padding: 1px 7px;
    flex-shrink: 0;
    font-variant-numeric: tabular-nums;
}}
</style>
""", unsafe_allow_html=True)


# ── HTML builders ─────────────────────────────────────────────────────────────

def _chip(text: str, color: str, bg: str) -> str:
    """Inline token chip for parsed query display."""
    return (
        f'<span style="display:inline-flex;align-items:center;gap:4px;'
        f'font-size:12px;font-weight:600;color:{color};'
        f'background:{bg};border:1px solid {color}30;'
        f'border-radius:6px;padding:3px 10px;margin:0 4px 4px 0;">'
        f'{text}</span>'
    )


def _query_tokens_html(pq: ParsedQuery) -> str:
    """Row of colored chips showing what was detected in the query."""
    if not pq.has_filters:
        return ""
    chips = ""
    for s in pq.skills:
        chips += _chip(f"⚡ {s}", CYAN, "rgba(6,182,212,0.10)")
    if pq.seniority:
        chips += _chip(f"🎯 {pq.seniority.title()}", AMBER, "rgba(245,158,11,0.10)")
    if pq.salary_min:
        chips += _chip(f"💰 ${int(pq.salary_min/1000)}k+", GREEN, "rgba(34,197,94,0.10)")
    if pq.location:
        chips += _chip(f"📍 {pq.location}", INDIGO, "rgba(99,102,241,0.10)")
    for t in pq.tokens[:2]:
        chips += _chip(f"🔍 {t.title()}", TEXT_MUTED, "rgba(255,255,255,0.06)")
    if not chips:
        return ""
    return f"""
    <div style="display:flex;flex-wrap:wrap;align-items:center;
                gap:0;margin:12px 0 6px;padding:0 2px;">
        <span style="font-size:11px;color:{TEXT_MUTED};margin-right:8px;">
            Searching for
        </span>
        {chips}
    </div>"""


def _result_card(job: dict, query: str = "") -> str:
    """A single job result card."""
    sen = str(job.get("seniority") or "")
    rem = str(job.get("remote_type") or "")
    country = str(job.get("country") or "")

    badges = ""
    if sen and sen.lower() not in ("none", "unspecified", "nan"):
        c = SENIORITY_COLORS.get(sen.lower(), TEXT_MUTED)
        badges += (
            f'<span style="font-size:11px;font-weight:600;color:{c};'
            f'background:{c}1a;border-radius:5px;padding:2px 8px;margin-left:6px;">'
            f'{sen.title()}</span>'
        )
    if rem and rem.lower() not in ("none", "unspecified", "nan"):
        c = REMOTE_COLORS.get(rem.lower(), TEXT_MUTED)
        badges += (
            f'<span style="font-size:11px;font-weight:600;color:{c};'
            f'background:{c}1a;border-radius:5px;padding:2px 8px;margin-left:6px;">'
            f'{rem.title()}</span>'
        )

    flag_map = {
        "US": "🇺🇸", "GB": "🇬🇧", "DE": "🇩🇪",
        "CA": "🇨🇦", "AU": "🇦🇺", "EU": "🇪🇺", "WORLDWIDE": "🌐",
    }
    flag = flag_map.get(country, "🌐")

    salary_html = ""
    if pd.notna(job.get("salary_min")) and (job.get("salary_min") or 0) > 0:
        sal_max = job.get("salary_max") or job.get("salary_min")
        salary_html = (
            f'<span style="font-size:13px;font-weight:700;color:{GREEN};">'
            f'${int(job["salary_min"]):,} – ${int(sal_max):,}</span>'
        )
    else:
        salary_html = (
            f'<span style="font-size:11px;color:{TEXT_MUTED};">Salary undisclosed</span>'
        )

    desc = str(job.get("description") or "")
    snippet = (desc[:210] + "…") if len(desc) > 210 else desc

    company = escape(str(job.get("company") or ""))
    location = escape(str(job.get("location") or ""))
    title = escape(str(job.get("title") or ""))
    url = escape(str(job.get("source_url") or "#"))

    return f"""
<div style="
    background:{CARD};border:1px solid {BORDER};border-radius:12px;
    padding:16px 20px;margin-bottom:8px;
    transition:border-color 0.15s,background 0.15s;
" onmouseover="this.style.borderColor='{BORDER_ACT}';this.style.background='{CARD_HOVER}'"
  onmouseout="this.style.borderColor='{BORDER}';this.style.background='{CARD}'">

    <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:12px;">
        <div style="flex:1;min-width:0;">
            <p style="font-size:15px;font-weight:700;color:{TEXT_PRIMARY};margin:0 0 5px;
                       line-height:1.3;">
                {title}{badges}
            </p>
            <p style="font-size:13px;color:{TEXT_SECONDARY};margin:0;">
                <span style="font-weight:600;color:{TEXT_PRIMARY};">{company}</span>
                &nbsp;·&nbsp;{flag} {location}
            </p>
        </div>
        <div style="flex-shrink:0;text-align:right;padding-top:2px;">
            {salary_html}
        </div>
    </div>

    <p style="font-size:12px;color:{TEXT_MUTED};margin:11px 0 13px;
              line-height:1.65;border-left:2px solid {BORDER};padding-left:10px;">
        {escape(snippet)}</p>

    <a href="{url}" target="_blank"
       style="font-size:11px;font-weight:600;color:{INDIGO};
              border:1px solid {INDIGO}33;border-radius:6px;padding:4px 12px;
              text-decoration:none;transition:background 0.15s;"
       onmouseover="this.style.background='{INDIGO}1a'"
       onmouseout="this.style.background='transparent'">
        View posting →
    </a>
</div>"""


def _facet_html(title: str, rows: list[tuple[str, int, str]]) -> str:
    """Sidebar facet section — label / count pairs with color-coded badges."""
    if not rows:
        return ""
    items_html = "".join(
        f'<div class="facet-row">'
        f'<span class="facet-label">{label}</span>'
        f'<span class="facet-count" style="color:{color};background:{color}1a;">{count:,}</span>'
        f'</div>'
        for label, count, color in rows[:6]
    )
    return f"""
<div class="facet-block">
    <p class="facet-heading">{title}</p>
    {items_html}
</div>"""


def _mini_stats_html(df: pd.DataFrame) -> str:
    """Compact salary + coverage signal in the sidebar."""
    sal = df[df["salary_min"].notna() & (df["salary_min"] > 0)]
    if sal.empty:
        return ""
    avg = int(sal["salary_min"].mean())
    top = int(sal[["salary_min", "salary_max"]].max().max())
    pct = int(len(sal) / max(len(df), 1) * 100)
    return f"""
<div style="background:{CARD};border:1px solid {BORDER};border-radius:10px;
            padding:14px 16px;margin-bottom:22px;">
    <p class="facet-heading" style="margin-bottom:10px;">Salary Signal</p>
    <div style="display:flex;flex-direction:column;gap:7px;">
        <div style="display:flex;justify-content:space-between;">
            <span style="font-size:12px;color:{TEXT_MUTED};">Avg min</span>
            <span style="font-size:13px;font-weight:700;color:{GREEN};">${avg:,}</span>
        </div>
        <div style="display:flex;justify-content:space-between;">
            <span style="font-size:12px;color:{TEXT_MUTED};">Top ceiling</span>
            <span style="font-size:13px;font-weight:700;color:{AMBER};">${top:,}</span>
        </div>
        <div style="margin-top:4px;">
            <div style="display:flex;justify-content:space-between;margin-bottom:4px;">
                <span style="font-size:11px;color:{TEXT_MUTED};">Salary disclosed</span>
                <span style="font-size:11px;color:{TEXT_MUTED};">{pct}%</span>
            </div>
            <div style="height:3px;background:{BORDER};border-radius:2px;">
                <div style="height:3px;width:{pct}%;background:{GREEN};border-radius:2px;"></div>
            </div>
        </div>
    </div>
</div>"""


def _empty_state_html() -> str:
    return f"""
<div style="text-align:center;padding:64px 24px;background:{CARD};
            border:1px solid {BORDER};border-radius:14px;">
    <p style="font-size:40px;margin:0 0 14px;">🔍</p>
    <p style="font-size:20px;font-weight:700;color:{TEXT_PRIMARY};margin:0 0 8px;">
        No matches — try a broader search</p>
    <p style="font-size:14px;color:{TEXT_MUTED};margin:0 0 20px;">
        Remove filters or simplify your keywords. Not sure what to search? Try the skills the market is actually hiring for.</p>
    <p style="font-size:13px;color:{TEXT_MUTED};">
        Example searches: &nbsp;
        <code style="background:{CARD};border:1px solid {BORDER};border-radius:4px;
                     padding:2px 8px;color:{TEXT_SECONDARY};">junior Python remote</code>
        &nbsp;·&nbsp;
        <code style="background:{CARD};border:1px solid {BORDER};border-radius:4px;
                     padding:2px 8px;color:{TEXT_SECONDARY};">React developer $80k</code>
    </p>
</div>"""


# ── Page render ───────────────────────────────────────────────────────────────

def render() -> None:
    _inject_css()

    # Promote any pending quick-search value into the widget key BEFORE the
    # text_input is created — the only safe window to write widget-bound keys.
    if _PENDING_KEY in st.session_state:
        st.session_state[_SEARCH_KEY] = st.session_state.pop(_PENDING_KEY)

    # ── Load data ──────────────────────────────────────────────────────────────
    try:
        jobs_df = _load_jobs()
    except Exception:
        st.error("Cannot connect to the database. Is PostgreSQL running?")
        return

    total_jobs = len(jobs_df)

    # ── Page header ────────────────────────────────────────────────────────────
    st.title("⌘ Find Your Next Role")
    st.caption(f"Search {total_jobs:,} live job postings by title, skill, company, salary, or plain language")
    st.divider()

    # Command bar — centered 70% width
    _, bar_col, _ = st.columns([1, 5, 1])
    with bar_col:
        st.markdown('<div class="cmd-wrap">', unsafe_allow_html=True)
        query = st.text_input(
            "search",
            placeholder="⌘  Try: junior Python remote · React developer $80k · AWS entry level · Stripe frontend",
            label_visibility="collapsed",
            key=_SEARCH_KEY,
        )
        st.markdown("</div>", unsafe_allow_html=True)

        st.markdown(
            f'<p style="text-align:center;font-size:12px;color:{TEXT_MUTED};margin:8px 0 0;">'
            f'Press Enter to search &nbsp;·&nbsp; '
            f'Understands skills, seniority, salary, company names</p>',
            unsafe_allow_html=True,
        )

    # ── Idle state — quick searches + market snapshot ─────────────────────────
    if not query:
        st.markdown(
            f'<p style="text-align:center;font-size:11px;font-weight:700;'
            f'letter-spacing:0.12em;text-transform:uppercase;color:{TEXT_MUTED};'
            f'margin:28px 0 12px;">Quick searches</p>',
            unsafe_allow_html=True,
        )

        quick = [
            ("💼", "Remote software engineer"),
            ("⚡", "Python data scientist"),
            ("🚀", "Senior backend $150k"),
            ("☁️", "AWS cloud engineer"),
            ("🤖", "Machine learning engineer"),
            ("🏢", "Senior React developer"),
        ]
        q_cols = st.columns(len(quick))
        for i, (icon, label) in enumerate(quick):
            with q_cols[i]:
                if st.button(f"{icon}  {label}", key=f"qs_{i}", use_container_width=True):
                    st.session_state[_PENDING_KEY] = label
                    st.rerun()

        # Market snapshot tiles
        st.markdown("<br>", unsafe_allow_html=True)
        n_companies = jobs_df["company"].nunique()
        n_salary    = int(jobs_df["salary_min"].notna().sum())
        n_remote    = int((jobs_df["remote_type"] == "remote").sum())

        st.markdown(f"""
        <div style="display:flex;gap:12px;justify-content:center;
                    flex-wrap:wrap;margin:8px 0 40px;">
            <div style="background:{CARD};border:1px solid {BORDER};border-radius:12px;
                        padding:18px 24px;min-width:140px;text-align:center;">
                <p style="font-size:28px;font-weight:800;color:{INDIGO};margin:0 0 4px;
                           font-variant-numeric:tabular-nums;">{total_jobs:,}</p>
                <p style="font-size:11px;color:{TEXT_MUTED};margin:0;
                           text-transform:uppercase;letter-spacing:0.08em;">Job Postings</p>
            </div>
            <div style="background:{CARD};border:1px solid {BORDER};border-radius:12px;
                        padding:18px 24px;min-width:140px;text-align:center;">
                <p style="font-size:28px;font-weight:800;color:{CYAN};margin:0 0 4px;
                           font-variant-numeric:tabular-nums;">{n_companies:,}</p>
                <p style="font-size:11px;color:{TEXT_MUTED};margin:0;
                           text-transform:uppercase;letter-spacing:0.08em;">Companies</p>
            </div>
            <div style="background:{CARD};border:1px solid {BORDER};border-radius:12px;
                        padding:18px 24px;min-width:140px;text-align:center;">
                <p style="font-size:28px;font-weight:800;color:{GREEN};margin:0 0 4px;
                           font-variant-numeric:tabular-nums;">{n_salary:,}</p>
                <p style="font-size:11px;color:{TEXT_MUTED};margin:0;
                           text-transform:uppercase;letter-spacing:0.08em;">With Salary</p>
            </div>
            <div style="background:{CARD};border:1px solid {BORDER};border-radius:12px;
                        padding:18px 24px;min-width:140px;text-align:center;">
                <p style="font-size:28px;font-weight:800;color:{AMBER};margin:0 0 4px;
                           font-variant-numeric:tabular-nums;">{n_remote:,}</p>
                <p style="font-size:11px;color:{TEXT_MUTED};margin:0;
                           text-transform:uppercase;letter-spacing:0.08em;">Remote Roles</p>
            </div>
        </div>
        """, unsafe_allow_html=True)
        return

    # ── Parse query ────────────────────────────────────────────────────────────
    pq = parse_query(query)
    result_df = execute_search(jobs_df, pq)

    # Show parsed tokens
    tokens_html = _query_tokens_html(pq)
    if tokens_html:
        _, tok_col, _ = st.columns([1, 5, 1])
        with tok_col:
            st.markdown(tokens_html, unsafe_allow_html=True)

    # ── Related searches (suggestions) ────────────────────────────────────────
    suggestions = get_suggestions(query, jobs_df)
    related = [s for s in suggestions if s["text"].lower() != query.lower()][:5]
    if related:
        st.markdown(
            f'<p style="font-size:11px;font-weight:700;letter-spacing:0.12em;'
            f'text-transform:uppercase;color:{TEXT_MUTED};margin:16px 0 8px;">'
            f'Related searches</p>',
            unsafe_allow_html=True,
        )
        sug_cols = st.columns(len(related))
        for i, sug in enumerate(related):
            with sug_cols[i]:
                if st.button(
                    f"{sug.get('icon', '🔍')}  {sug['text']}",
                    key=f"sug_{i}",
                    use_container_width=True,
                ):
                    st.session_state[_SEARCH_KEY] = sug["text"]
                    st.rerun()

    st.divider()

    # ── Main layout: Facets (left) + Results (right) ──────────────────────────
    col_left, col_right = st.columns([1, 3], gap="large")

    # ── LEFT — Facets ──────────────────────────────────────────────────────────
    with col_left:
        # Result count
        st.markdown(
            f'<p style="font-size:26px;font-weight:800;color:{TEXT_PRIMARY};'
            f'margin:0 0 6px;font-variant-numeric:tabular-nums;letter-spacing:-0.02em;">'
            f'{len(result_df):,}'
            f'<span style="font-size:15px;font-weight:500;color:{TEXT_MUTED};'
            f'margin-left:6px;">results</span></p>',
            unsafe_allow_html=True,
        )

        if result_df.empty:
            st.markdown(_empty_state_html(), unsafe_allow_html=True)
            return

        st.markdown(
            f'<p style="font-size:12px;color:{TEXT_MUTED};margin:0 0 20px;">'
            f'Filtered from {total_jobs:,} total postings</p>',
            unsafe_allow_html=True,
        )

        # Salary signal (before other facets — high value)
        st.markdown(_mini_stats_html(result_df), unsafe_allow_html=True)

        # Company facet
        co_counts = result_df["company"].value_counts()
        co_items = [(c, v, CYAN) for c, v in co_counts.head(6).items()]
        st.markdown(_facet_html("Top Companies", co_items), unsafe_allow_html=True)

        # Seniority facet
        sen_counts = result_df["seniority"].value_counts()
        sen_counts = sen_counts[~sen_counts.index.isin(["unspecified", "nan", ""])]
        if not sen_counts.empty:
            sen_items = [
                (s.title(), v, SENIORITY_COLORS.get(str(s).lower(), TEXT_MUTED))
                for s, v in sen_counts.head(6).items()
            ]
            st.markdown(_facet_html("Seniority", sen_items), unsafe_allow_html=True)

        # Work mode facet
        rem_counts = result_df["remote_type"].value_counts()
        rem_counts = rem_counts[~rem_counts.index.isin(["unspecified", "nan", ""])]
        if not rem_counts.empty:
            rem_items = [
                (r.title(), v, REMOTE_COLORS.get(str(r).lower(), TEXT_MUTED))
                for r, v in rem_counts.head(4).items()
            ]
            st.markdown(_facet_html("Work Mode", rem_items), unsafe_allow_html=True)

        # Country facet
        if "country" in result_df.columns:
            co_flag = {"US": "🇺🇸", "GB": "🇬🇧", "WORLDWIDE": "🌐",
                       "DE": "🇩🇪", "CA": "🇨🇦", "AU": "🇦🇺", "EU": "🇪🇺"}
            cnt_counts = result_df["country"].value_counts()
            cnt_items = [
                (f"{co_flag.get(str(c), '🌐')} {c}", v, INDIGO)
                for c, v in cnt_counts.head(5).items()
            ]
            st.markdown(_facet_html("Country", cnt_items), unsafe_allow_html=True)

    # ── RIGHT — Results ────────────────────────────────────────────────────────
    with col_right:
        if result_df.empty:
            st.markdown(_empty_state_html(), unsafe_allow_html=True)
            return

        total_pages = max(1, math.ceil(len(result_df) / PAGE_SIZE))

        if total_pages > 1:
            pg_c, _ = st.columns([1, 3])
            with pg_c:
                page = st.number_input(
                    f"Page (of {total_pages})",
                    min_value=1, max_value=total_pages, value=1, step=1,
                    key="search_page",
                )
        else:
            page = 1

        start   = (page - 1) * PAGE_SIZE
        page_df = result_df.iloc[start: start + PAGE_SIZE]

        # Render all cards in a single markdown block (perf: one st call)
        st.markdown(
            "".join(_result_card(row, query) for _, row in page_df.iterrows()),
            unsafe_allow_html=True,
        )

        if total_pages > 1:
            st.markdown(
                f'<p style="text-align:center;color:{TEXT_MUTED};font-size:12px;'
                f'padding:14px 0 6px;">'
                f'Page {page} of {total_pages} &nbsp;·&nbsp; {len(result_df):,} results</p>',
                unsafe_allow_html=True,
            )
