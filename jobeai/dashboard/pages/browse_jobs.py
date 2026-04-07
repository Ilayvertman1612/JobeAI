"""
Browse Jobs page — interactive job explorer with server-side filtering.

All filtering is pushed to PostgreSQL so the page scales to any dataset size.
Filter state is preserved in session_state across page navigations.
"""

import math
import re
import urllib.parse
from datetime import datetime, timezone

import pandas as pd
import streamlit as st
from markupsafe import escape

from jobeai.analytics.queries import get_jobs_filtered, available_countries, search_stats
from jobeai.dashboard.utils import strip_html, get_flag
from jobeai.dashboard.theme import (
    AMBER, BORDER, BORDER_ACT, CARD, CYAN, GREEN, INDIGO,
    PALETTE, ROSE, REMOTE_COLORS, SENIORITY_COLORS,
    TEXT_MUTED, TEXT_PRIMARY, TEXT_SECONDARY,
    company_color, page_header,
)

PAGE_SIZE = 25

# ── Filter state defaults ──────────────────────────────────────────────────────
_DEFAULTS: dict = {
    "browse_q":         "",
    "browse_country":   "All countries",
    "browse_sort":      "Newest first",
    "browse_seniority": "All seniority",
    "browse_remote":    "All types",
    "browse_salary":    "Any salary",
    "browse_page":      1,
}


def _init_state() -> None:
    for k, v in _DEFAULTS.items():
        if k not in st.session_state:
            st.session_state[k] = v


def _clear_filters() -> None:
    for k, v in _DEFAULTS.items():
        st.session_state[k] = v
    st.session_state.pop("_filter_sig", None)


def _apply_history(term: str) -> None:
    st.session_state["browse_q"]    = term
    st.session_state["browse_page"] = 1


# ── Safe field helpers ─────────────────────────────────────────────────────────

def _s(val, fallback: str = "") -> str:
    if val is None:
        return fallback
    try:
        if pd.isna(val):
            return fallback
    except (TypeError, ValueError):
        pass
    return str(val).strip()


def _hl(text: str, term: str) -> str:
    """HTML-escape text and highlight the search term safely."""
    safe = str(escape(text))
    if not term or len(term.strip()) < 2:
        return safe
    pattern = re.compile(re.escape(term.strip()), re.IGNORECASE)
    return pattern.sub(
        lambda m: (
            f'<mark style="background:#6366f125;color:#818cf8;'
            f'border-radius:3px;padding:0 2px;">{m.group()}</mark>'
        ),
        safe,
    )


# ── Time-ago helper ────────────────────────────────────────────────────────────

def _time_ago(scraped) -> tuple[str, str]:
    """Return (label, color) for a scraped_at timestamp."""
    if not scraped:
        return "", TEXT_MUTED
    try:
        if isinstance(scraped, str):
            dt = datetime.fromisoformat(scraped.replace("Z", "+00:00"))
        else:
            dt = scraped
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        diff = datetime.now(timezone.utc) - dt
        days  = diff.days
        hours = diff.seconds // 3600
        if days == 0 and hours < 1:
            return "🟢 Just posted", "#10b981"
        if days == 0:
            return f"🟢 {hours}h ago", "#10b981"
        if days <= 3:
            return f"🟡 {days}d ago", "#f59e0b"
        return f"{days}d ago", TEXT_MUTED
    except Exception:
        return "", TEXT_MUTED


# ── Premium job card ───────────────────────────────────────────────────────────

_REMOTE_BADGES = {
    "remote": ("🌍 Remote",  "rgba(16,185,129,0.10)", "#10b981"),
    "hybrid": ("🏢 Hybrid",  "rgba(245,158,11,0.10)", "#f59e0b"),
    "onsite": ("📍 On-site", "rgba(99,102,241,0.10)", "#a5b4fc"),
}

_SEN_COLORS = {
    "intern":    "#6b7280",
    "junior":    "#06b6d4",
    "mid":       "#6366f1",
    "senior":    "#10b981",
    "staff":     "#f59e0b",
    "principal": "#ef4444",
    "lead":      "#a855f7",
    "director":  "#f43f5e",
}


def render_job_card(job: dict, search_term: str = "") -> str:
    title    = _s(job.get("title"),      "Untitled Position")
    company  = _s(job.get("company"),    "Unknown Company")
    location = _s(job.get("location"))
    country  = _s(job.get("country"))
    remote   = _s(job.get("remote_type"))
    seniority= _s(job.get("seniority"))
    sal_min  = job.get("salary_min")
    sal_max  = job.get("salary_max")
    url      = _s(job.get("source_url"))
    ai_done  = _s(job.get("extraction_status")) == "done"
    scraped  = job.get("scraped_at")

    # Description snippet — already clean from DB, strip any residual
    raw_desc = _s(job.get("description"))
    desc     = strip_html(raw_desc, 180) if raw_desc else ""

    # Skills from extracted_skills (JSON array column)
    raw_skills = job.get("skills")
    if isinstance(raw_skills, list):
        skills = [s for s in raw_skills if isinstance(s, str) and s][:6]
    else:
        skills = []

    # Derived
    color   = company_color(company)
    initial = company[0].upper() if company else "?"
    flag    = get_flag(country) if country else ""

    # Salary
    try:
        has_min = sal_min is not None and not pd.isna(sal_min) and float(sal_min) > 0
        has_max = sal_max is not None and not pd.isna(sal_max) and float(sal_max) > 0
    except (TypeError, ValueError):
        has_min = has_max = False

    if has_min and has_max:
        salary_str   = f"${int(float(sal_min))//1000}k – ${int(float(sal_max))//1000}k"
        salary_color = "#10b981"
    elif has_min:
        salary_str   = f"From ${int(float(sal_min))//1000}k"
        salary_color = "#10b981"
    elif has_max:
        salary_str   = f"Up to ${int(float(sal_max))//1000}k"
        salary_color = "#10b981"
    else:
        salary_str   = "Salary not disclosed"
        salary_color = "#484f58"

    # Remote badge
    r_info = _REMOTE_BADGES.get(remote.lower() if remote else "")
    remote_html = (
        f'<span style="font-size:11px;padding:2px 9px;'
        f'background:{r_info[1]};color:{r_info[2]};'
        f'border-radius:4px;font-weight:600;">{r_info[0]}</span>'
    ) if r_info else ""

    # Seniority badge
    sen_color = _SEN_COLORS.get(seniority.lower(), "#484f58") if seniority else ""
    seniority_html = (
        f'<span style="font-size:11px;padding:2px 9px;'
        f'background:rgba(0,0,0,0.35);color:{sen_color};'
        f'border:1px solid {sen_color}40;'
        f'border-radius:4px;font-weight:600;text-transform:capitalize;">'
        f'{seniority}</span>'
    ) if seniority and seniority.lower() not in ("", "none", "unknown", "nan", "unspecified") else ""

    # Skill pills
    skill_pills = ""
    for skill in skills:
        skill_pills += (
            f'<span style="display:inline-block;'
            f'background:rgba(99,102,241,0.10);'
            f'border:1px solid rgba(99,102,241,0.22);'
            f'color:#a5b4fc;border-radius:4px;'
            f'padding:2px 8px;font-size:11px;margin:2px;font-weight:500;">'
            f'{escape(skill)}</span>'
        )
    remaining = len(raw_skills) - 6 if isinstance(raw_skills, list) else 0
    if remaining > 0:
        skill_pills += (
            f'<span style="color:#484f58;font-size:11px;margin-left:4px;">'
            f'+{remaining} more</span>'
        )

    # AI analyzed badge
    ai_badge = (
        '<span style="font-size:10px;padding:2px 7px;'
        'background:rgba(99,102,241,0.08);color:#6366f1;'
        'border-radius:3px;font-weight:600;margin-left:6px;">'
        '✦ AI analyzed</span>'
    ) if ai_done else ""

    # Time ago
    time_str, time_color = _time_ago(scraped)

    # Location display
    loc_parts = []
    if flag and country:
        loc_parts.append(f"{flag} {country}")
    elif location:
        loc_parts.append(f"📍 {location[:35]}")
    loc_display = " · ".join(loc_parts)

    # Title with search highlight
    t_hl  = _hl(title,   search_term)
    co_hl = _hl(company, search_term)

    # Apply button
    apply_btn = (
        f'<a href="{url}" target="_blank" style="'
        f'display:inline-flex;align-items:center;gap:6px;'
        f'padding:7px 16px;'
        f'background:rgba(99,102,241,0.14);'
        f'border:1px solid rgba(99,102,241,0.38);'
        f'border-radius:6px;color:#a5b4fc;'
        f'font-size:12px;font-weight:600;'
        f'text-decoration:none;white-space:nowrap;">'
        f'Apply Now →</a>'
    ) if url else ""

    # Description snippet with search highlight
    desc_html = (
        f'<p style="font-size:12px;color:#8b949e;margin:0 0 12px;'
        f'line-height:1.6;display:-webkit-box;-webkit-line-clamp:2;'
        f'-webkit-box-orient:vertical;overflow:hidden;">'
        f'{_hl(desc, search_term)}</p>'
    ) if desc and desc != "No description available" else ""

    # Build as compact single-line HTML — multi-line indented strings trigger
    # Streamlit's Markdown parser to treat 4-space-indented lines as code blocks.
    return (
        f'<div style="background:#0d1117;border:1px solid #21262d;border-radius:12px;'
        f'padding:20px 22px;margin:6px 0;transition:border-color 0.15s,box-shadow 0.15s;"'
        f' onmouseover="this.style.borderColor=\'#6366f1\';this.style.boxShadow=\'0 0 0 1px rgba(99,102,241,0.18)\'"'
        f' onmouseout="this.style.borderColor=\'#21262d\';this.style.boxShadow=\'none\'">'
        f'<div style="display:flex;gap:14px;align-items:flex-start;">'
        # Company avatar
        f'<div style="width:44px;height:44px;border-radius:10px;background:{color};min-width:44px;'
        f'display:flex;align-items:center;justify-content:center;'
        f'font-size:18px;font-weight:800;color:white;letter-spacing:-1px;">{initial}</div>'
        # Main content
        f'<div style="flex:1;min-width:0;">'
        # Row 1: title + badges
        f'<div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;margin-bottom:4px;">'
        f'<span style="font-size:16px;font-weight:700;color:#e6edf3;letter-spacing:-0.3px;">{t_hl}</span>'
        f'{seniority_html}{ai_badge}'
        f'</div>'
        # Row 2: company · location · time
        f'<div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:10px;">'
        f'<a href="?company={urllib.parse.quote_plus(company)}" target="_self"'
        f' style="font-size:13px;color:#c9d1d9;font-weight:600;text-decoration:none;">{co_hl}</a>'
        + (f'<span style="color:#30363d">·</span><span style="font-size:12px;color:#8b949e;">{loc_display}</span>' if loc_display else '')
        + (f'<span style="color:#30363d">·</span><span style="font-size:11px;color:{time_color};">{time_str}</span>' if time_str else '')
        + '</div>'
        # Row 3: salary + remote
        f'<div style="display:flex;align-items:center;gap:8px;margin-bottom:10px;">'
        f'<span style="font-size:14px;font-weight:700;color:{salary_color};">💰 {salary_str}</span>'
        f'{remote_html}</div>'
        # Row 4: skill pills
        + (f'<div style="margin-bottom:10px;">{skill_pills}</div>' if skill_pills else '')
        # Row 5: description
        + desc_html
        # Row 6: apply button
        + f'<div style="display:flex;justify-content:flex-end;">{apply_btn}</div>'
        + '</div></div></div>'
    )


# ── Detail panel (full description on toggle) ──────────────────────────────────

def _render_detail(job) -> None:
    desc = strip_html(_s(job.get("description")), max_length=5000)
    st.markdown(
        f'<div style="border-top:1px solid {BORDER};margin:4px 0 12px;"></div>',
        unsafe_allow_html=True,
    )
    full = desc or "No description available."
    st.markdown(
        f'<p style="font-size:10px;font-weight:700;color:{TEXT_MUTED};'
        f'text-transform:uppercase;letter-spacing:0.07em;margin:0 0 8px;">Description</p>'
        f'<p style="font-size:13px;color:{TEXT_SECONDARY};'
        f'line-height:1.75;white-space:pre-wrap;margin:0;">{escape(full)}</p>',
        unsafe_allow_html=True,
    )


# ── Main entry point ───────────────────────────────────────────────────────────

def render() -> None:
    try:
        _render_inner()
    except Exception as exc:
        st.error("Something went wrong loading this page. Please refresh.")
        with st.expander("Technical details"):
            st.code(str(exc))
        if st.button("\U0001f504 Retry"):
            st.cache_data.clear()
            st.rerun()


def _render_inner() -> None:
    _init_state()

    page_header("Browse All Jobs", "Search and filter real-time job postings across all sources", "📋")

    # ── Search history chips ──────────────────────────────────────────────────
    history: list[str] = st.session_state.get("search_history", [])
    if history:
        st.caption("Recent searches:")
        chip_cols = st.columns(min(len(history), 5))
        for i, term in enumerate(history[:5]):
            with chip_cols[i]:
                st.button(
                    term, key=f"hist_{i}",
                    on_click=_apply_history, args=(term,),
                    use_container_width=True,
                )

    # ── Smart search bar ──────────────────────────────────────────────────────
    st.markdown("""
<style>
div[data-testid="stTextInput"] input {
    background: #0d1117 !important;
    border: 1px solid #30363d !important;
    border-radius: 10px !important;
    color: #e6edf3 !important;
    font-size: 15px !important;
    padding: 12px 16px !important;
    height: 50px !important;
}
div[data-testid="stTextInput"] input:focus {
    border-color: #6366f1 !important;
    box-shadow: 0 0 0 3px rgba(99,102,241,0.15) !important;
    outline: none !important;
}
div[data-testid="stTextInput"] input::placeholder {
    color: #484f58 !important;
}
</style>
""", unsafe_allow_html=True)

    # Get total job count for placeholder
    try:
        from jobeai.analytics.queries import overview_metrics
        _om = overview_metrics()
        _total_jobs = _om.get("total_jobs", 0)
    except Exception:
        _total_jobs = 0

    st.text_input(
        label="",
        placeholder=f"🔍  Search {_total_jobs:,} real jobs — title, company, skill, keyword…",
        key="browse_q",
        label_visibility="collapsed",
    )

    # ── Filter row ────────────────────────────────────────────────────────────
    with st.container():
        r1c1, r1c2, r1c3, r1c4, r1c5 = st.columns([1, 1, 1, 1, 1])
        with r1c1:
            try:
                _country_codes = available_countries()
            except Exception:
                _country_codes = ["US", "GB"]
            _country_opts = ["All countries"] + [
                f"{get_flag(c)} {c}" for c in _country_codes
            ]
            st.selectbox(
                "Country", _country_opts, key="browse_country",
                label_visibility="collapsed",
            )
        with r1c2:
            st.selectbox(
                "Seniority",
                ["All seniority", "intern", "junior", "mid", "senior", "lead", "staff", "principal", "director"],
                key="browse_seniority",
                label_visibility="collapsed",
            )
        with r1c3:
            st.selectbox(
                "Work type", ["All types", "remote", "hybrid", "onsite"],
                key="browse_remote",
                label_visibility="collapsed",
            )
        with r1c4:
            st.selectbox(
                "Salary",
                ["Any salary", "Under $80k", "$80k \u2013 $120k",
                 "$120k \u2013 $160k", "$160k+"],
                key="browse_salary",
                label_visibility="collapsed",
            )
        with r1c5:
            st.selectbox(
                "Sort",
                ["Newest first", "Salary: High \u2192 Low", "Salary: Low \u2192 High"],
                key="browse_sort",
                label_visibility="collapsed",
            )

    st.button("✕  Clear filters", on_click=_clear_filters)

    # ── Read current filter values ────────────────────────────────────────────
    search    = _s(st.session_state.get("browse_q"))
    _raw_country = _s(st.session_state.get("browse_country"), "All countries")
    country   = _raw_country.split()[-1] if _raw_country not in ("All countries", "") else "All countries"
    sort_lbl  = _s(st.session_state.get("browse_sort"),      "Newest first")
    seniority = _s(st.session_state.get("browse_seniority"), "All seniority")
    remote    = _s(st.session_state.get("browse_remote"),    "All types")
    salary_f  = _s(st.session_state.get("browse_salary"),    "Any salary")

    sort_map = {
        "Newest first":              "newest",
        "Salary: High \u2192 Low": "salary_high",
        "Salary: Low \u2192 High": "salary_low",
    }
    sort_key = sort_map.get(sort_lbl, "newest")

    # Detect filter change → reset to page 1
    filter_sig = (search, country, sort_key, seniority, remote, salary_f)
    prev_sig   = st.session_state.get("_filter_sig")
    if prev_sig is not None and prev_sig != filter_sig:
        st.session_state["browse_page"] = 1
    st.session_state["_filter_sig"] = filter_sig

    # Persist search history
    if search and search not in st.session_state.get("search_history", []):
        hist = st.session_state.get("search_history", [])
        hist.insert(0, search)
        st.session_state["search_history"] = hist[:5]

    # ── Server-side query ─────────────────────────────────────────────────────
    current_page = max(1, int(st.session_state.get("browse_page", 1)))

    with st.spinner("Loading jobs\u2026"):
        try:
            page_df, total = get_jobs_filtered(
                search=search,
                country=country,
                remote_type=remote,
                seniority=seniority,
                salary_filter=salary_f,
                sort_by=sort_key,
                page=current_page,
                page_size=PAGE_SIZE,
            )
        except Exception as exc:
            st.error("Unable to load jobs. Is PostgreSQL running?")
            with st.expander("Technical details"):
                st.code(str(exc))
            return

    total_pages  = max(1, math.ceil(total / PAGE_SIZE))
    current_page = min(current_page, total_pages)

    has_filters = (
        search
        or country != "All countries"
        or seniority != "All seniority"
        or remote != "All types"
        or salary_f != "Any salary"
    )

    # ── Results header ─────────────────────────────────────────────────────────
    col_count, col_pg, _ = st.columns([3, 1, 3])

    with col_count:
        label = "jobs match your filters" if has_filters else "jobs indexed"
        st.markdown(
            f'<p style="font-size:13px;color:{TEXT_SECONDARY};margin:6px 0 4px;">'
            f'<b style="font-size:22px;font-weight:800;color:{TEXT_PRIMARY};">{total:,}</b>'
            f'&nbsp;{label}</p>',
            unsafe_allow_html=True,
        )

    # ── Smart search hints ────────────────────────────────────────────────────
    if search and len(search.strip()) >= 2:
        try:
            hints = search_stats(search)
            if hints and hints.get("count", 0) > 0:
                med = hints.get("median_salary", 0)
                co  = hints.get("top_company", "")
                pills = []
                if med and med > 0:
                    pills.append(
                        f'<span style="background:rgba(16,185,129,0.08);'
                        f'border:1px solid rgba(16,185,129,0.25);'
                        f'color:#10b981;border-radius:999px;'
                        f'padding:3px 12px;font-size:12px;font-weight:600;">'
                        f'💰 ${int(med) // 1000}k median salary</span>'
                    )
                if co:
                    pills.append(
                        f'<span style="background:rgba(99,102,241,0.08);'
                        f'border:1px solid rgba(99,102,241,0.25);'
                        f'color:#818cf8;border-radius:999px;'
                        f'padding:3px 12px;font-size:12px;font-weight:600;">'
                        f'🏢 {escape(str(co))} hiring most</span>'
                    )
                if pills:
                    st.markdown(
                        f'<div style="display:flex;gap:8px;flex-wrap:wrap;'
                        f'margin:0 0 12px;">{"".join(pills)}</div>',
                        unsafe_allow_html=True,
                    )
        except Exception:
            pass

    if total == 0 or page_df.empty:
        search_label = f' for &quot;{search}&quot;' if search else ""
        st.markdown(
            f'<div style="text-align:center;padding:60px 24px;'
            f'background:#0d1117;border:1px solid #21262d;border-radius:14px;margin-top:16px;">'
            f'<div style="font-size:48px;margin-bottom:16px;">🔍</div>'
            f'<h3 style="color:#e6edf3;font-size:18px;font-weight:700;margin:0 0 8px;">'
            f'No jobs found{search_label}</h3>'
            f'<p style="color:#8b949e;font-size:14px;margin:0 0 16px;">'
            f'Try a different search term or clear your filters.</p>'
            f'</div>',
            unsafe_allow_html=True,
        )
        return

    with col_pg:
        new_page = st.number_input(
            f"Page (of {total_pages})",
            min_value=1,
            max_value=total_pages,
            value=current_page,
            step=1,
        )
        if int(new_page) != current_page:
            st.session_state["browse_page"] = int(new_page)
            st.rerun()

    # ── Job cards ──────────────────────────────────────────────────────────────
    for i, (_, job) in enumerate(page_df.iterrows()):
        try:
            job_id = str(job.get("id", i))
            url    = _s(job.get("source_url"))

            st.markdown(
                render_job_card(dict(job), search_term=search),
                unsafe_allow_html=True,
            )

            # Save / unsave + full description toggle
            btn_col1, btn_col2, _ = st.columns([1, 1, 5])
            with btn_col1:
                saved = st.session_state.get("saved_jobs", {})
                if url and url in saved:
                    if st.button("✅ Saved", key=f"unsave_{job_id}_{i}", use_container_width=True):
                        del st.session_state["saved_jobs"][url]
                        st.rerun()
                else:
                    if st.button("💾 Save", key=f"save_{job_id}_{i}", use_container_width=True):
                        st.session_state.setdefault("saved_jobs", {})[url] = dict(job)
                        st.rerun()
            with btn_col2:
                if st.button("Details ↓", key=f"vd_{job_id}_{i}", use_container_width=True):
                    _k = f"desc_open_{job_id}"
                    st.session_state[_k] = not st.session_state.get(_k, False)
                    st.rerun()

            if st.session_state.get(f"desc_open_{job_id}", False):
                _render_detail(job)

        except Exception:
            st.warning("Could not render this job card.", icon="\u26a0\ufe0f")

    # ── Footer ─────────────────────────────────────────────────────────────────
    if total_pages > 1:
        st.markdown(
            f'<p style="text-align:center;color:{TEXT_MUTED};font-size:12px;'
            f'padding:14px 0 4px;">Page {current_page} of {total_pages}'
            f" &nbsp;&middot;&nbsp; {total:,} total results</p>",
            unsafe_allow_html=True,
        )
