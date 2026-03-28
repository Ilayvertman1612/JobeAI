"""
Browse Jobs page — interactive job explorer with server-side filtering.

All filtering is pushed to PostgreSQL so the page scales to any dataset size.
Filter state is preserved in session_state across page navigations.
"""

import math
import re

import pandas as pd
import streamlit as st
from markupsafe import escape

from jobeai.analytics.queries import get_jobs_filtered
from jobeai.dashboard.theme import (
    AMBER, BORDER, BORDER_ACT, CARD, CYAN, GREEN, INDIGO,
    PALETTE, ROSE, REMOTE_COLORS, SENIORITY_COLORS,
    TEXT_MUTED, TEXT_PRIMARY, TEXT_SECONDARY,
)

PAGE_SIZE = 25

# ── Skill lookup for badge extraction ─────────────────────────────────────────
try:
    from jobeai.processing.skill_extractor import SKILL_DICTIONARY as _SD
    _SKILL_FLAT: dict[str, tuple[str, str]] = {
        s.lower(): (s, cat)
        for cat, skills in _SD.items()
        for s in skills
    }
except Exception:
    _SKILL_FLAT = {}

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
    """on_click callback: reset all filter keys to defaults."""
    for k, v in _DEFAULTS.items():
        st.session_state[k] = v
    st.session_state.pop("_filter_sig", None)


def _apply_history(term: str) -> None:
    """on_click callback: fill search bar from a history chip."""
    st.session_state["browse_q"]   = term
    st.session_state["browse_page"] = 1


# ── Safe field helpers ─────────────────────────────────────────────────────────

def _s(val, fallback: str = "") -> str:
    """Return val as a non-None string; use fallback for None/NaN."""
    if val is None:
        return fallback
    try:
        if pd.isna(val):
            return fallback
    except (TypeError, ValueError):
        pass
    return str(val).strip()


def _salary_html(job) -> str:
    """Render salary as HTML — handles all NULL combinations."""
    try:
        sal_min = job.get("salary_min")
        sal_max = job.get("salary_max")
        has_min = sal_min is not None and not pd.isna(sal_min) and float(sal_min) > 0
        has_max = sal_max is not None and not pd.isna(sal_max) and float(sal_max) > 0
    except (TypeError, ValueError):
        has_min = has_max = False

    if has_min and has_max:
        return (
            f'<span style="font-size:14px;font-weight:700;color:{GREEN};">'
            f"${int(float(sal_min)):,}\u2013${int(float(sal_max)):,}</span>"
        )
    if has_max:
        return (
            f'<span style="font-size:13px;font-weight:600;color:{GREEN};">'
            f"Up to ${int(float(sal_max)):,}</span>"
        )
    if has_min:
        return (
            f'<span style="font-size:13px;font-weight:600;color:{GREEN};">'
            f"From ${int(float(sal_min)):,}</span>"
        )
    return f'<span style="font-size:12px;color:{TEXT_MUTED};">Salary not disclosed</span>'


def _badge(text: str, color: str) -> str:
    return (
        f'<span style="font-size:11px;font-weight:600;color:{color};'
        f"background:rgba(0,0,0,.3);border:1px solid {color}30;"
        f'border-radius:20px;padding:2px 9px;margin-left:6px;">{text}</span>'
    )


def _circle(company: str) -> str:
    initial = company[0].upper() if company else "?"
    color   = PALETTE[abs(hash(company)) % len(PALETTE)]
    return (
        f'<div style="width:40px;height:40px;border-radius:10px;flex-shrink:0;'
        f"background:{color}20;border:1px solid {color}40;"
        f"display:flex;align-items:center;justify-content:center;"
        f'font-size:15px;font-weight:800;color:{color};">{initial}</div>'
    )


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


def _skills_in_desc(description: str) -> list[tuple[str, str]]:
    """Keyword-scan description for known skills; return up to 12 (name, category) pairs."""
    if not description or not _SKILL_FLAT:
        return []
    desc_lower = description.lower()
    found: list[tuple[str, str]] = []
    seen: set[str] = set()
    for lower_name, (name, cat) in _SKILL_FLAT.items():
        if lower_name in seen:
            continue
        if re.search(rf"\b{re.escape(lower_name)}\b", desc_lower):
            found.append((name, cat))
            seen.add(lower_name)
    return found[:12]


# ── Card rendering ─────────────────────────────────────────────────────────────

_CAT_COLORS: dict[str, str] = {
    "language":  INDIGO, "framework": CYAN,  "database": GREEN,
    "cloud":     AMBER,  "devops":    ROSE,  "data":     "#a855f7",
    "other":     TEXT_MUTED,
}

_FLAGS: dict[str, str] = {"US": "\U0001f1fa\U0001f1f8", "GB": "\U0001f1ec\U0001f1e7"}


def _render_card(job, search_term: str = "") -> str:
    title   = _s(job.get("title"),       "Untitled Position")
    company = _s(job.get("company"),     "Unknown Company")
    loc     = _s(job.get("location"),    "Location not specified")
    sen     = _s(job.get("seniority"))
    rem     = _s(job.get("remote_type"))
    country = _s(job.get("country"))
    desc    = _s(job.get("description"), "No description available.")
    snippet = (desc[:220] + "\u2026") if len(desc) > 220 else desc

    badges = ""
    if sen and sen.lower() not in ("", "none", "unspecified", "nan"):
        badges += _badge(sen.title(), SENIORITY_COLORS.get(sen.lower(), TEXT_MUTED))
    if rem and rem.lower() not in ("", "none", "unspecified", "nan"):
        badges += _badge(rem.title(), REMOTE_COLORS.get(rem.lower(), TEXT_MUTED))

    flag = _FLAGS.get(country, "\U0001f310")
    t    = _hl(title,   search_term)
    co   = _hl(company, search_term)
    loc_ = _hl(loc,     search_term)
    snip = _hl(snippet, search_term)

    return f"""
    <div style="background:{CARD};border:1px solid {BORDER};border-radius:12px;
                padding:18px 22px;margin-bottom:4px;transition:border-color 0.2s;"
         onmouseover="this.style.borderColor='{BORDER_ACT}'"
         onmouseout="this.style.borderColor='{BORDER}'">
        <div style="display:flex;gap:14px;align-items:flex-start;">
            {_circle(company)}
            <div style="flex:1;min-width:0;">
                <div style="display:flex;justify-content:space-between;
                            align-items:flex-start;flex-wrap:wrap;gap:8px;">
                    <div style="flex:1;min-width:0;">
                        <p style="font-size:16px;font-weight:700;color:{TEXT_PRIMARY};
                                   margin:0 0 4px;line-height:1.3;">{t}{badges}</p>
                        <p style="font-size:13px;color:{TEXT_SECONDARY};margin:0;">
                            <b style="color:{TEXT_PRIMARY};">{co}</b>
                            &nbsp;&middot;&nbsp;{loc_}&nbsp;&middot;&nbsp;{flag}
                        </p>
                    </div>
                    <div style="text-align:right;white-space:nowrap;flex-shrink:0;margin-left:8px;">
                        {_salary_html(job)}
                    </div>
                </div>
                <p style="font-size:13px;color:{TEXT_MUTED};margin:10px 0 0;line-height:1.65;
                          border-left:2px solid {BORDER};padding-left:12px;">{snip}</p>
            </div>
        </div>
    </div>"""


def _render_detail(job) -> None:
    """Expander content: skill badges + full description + action buttons."""
    url = _s(job.get("source_url"))

    # Skill badges extracted from description
    skills = _skills_in_desc(_s(job.get("description")))
    if skills:
        badge_html = " ".join(
            f'<span style="font-size:11px;font-weight:600;'
            f"color:{_CAT_COLORS.get(cat, TEXT_MUTED)};"
            f"background:rgba(0,0,0,.35);"
            f"border:1px solid {_CAT_COLORS.get(cat, TEXT_MUTED)}30;"
            f'border-radius:20px;padding:3px 10px;">{name}</span>'
            for name, cat in skills
        )
        st.markdown(
            f'<div style="margin-bottom:12px;display:flex;flex-wrap:wrap;gap:6px;">'
            f"{badge_html}</div>",
            unsafe_allow_html=True,
        )

    # Full description (sub-expander)
    full = _s(job.get("description"), "No description available.")
    with st.expander("Full description", expanded=False):
        st.markdown(
            f'<p style="font-size:13px;color:{TEXT_SECONDARY};'
            f'line-height:1.75;white-space:pre-wrap;">{escape(full)}</p>',
            unsafe_allow_html=True,
        )

    # Action row
    c1, c2, c3, _ = st.columns([1, 1, 2, 2])
    job_id = str(job.get("id", abs(hash(url))))

    with c1:
        saved = st.session_state.get("saved_jobs", {})
        if url and url in saved:
            if st.button("\u2705 Saved", key=f"unsave_{job_id}", use_container_width=True):
                del st.session_state["saved_jobs"][url]
                st.rerun()
        else:
            if st.button("\U0001f4be Save", key=f"save_{job_id}", use_container_width=True):
                st.session_state.setdefault("saved_jobs", {})[url] = dict(job)
                st.rerun()

    with c2:
        if url:
            st.link_button("View posting \u2192", url, use_container_width=True)

    with c3:
        if url:
            st.code(url, language=None)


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
    from jobeai.dashboard.theme import page_header
    _init_state()

    st.title("🔍 Job Explorer")
    st.caption("Search and filter real-time job postings · Saves last until you close the browser tab")
    st.divider()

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

    # ── Filter bar ────────────────────────────────────────────────────────────
    with st.container():
        r1c1, r1c2, r1c3 = st.columns([4, 1, 1])
        with r1c1:
            st.text_input(
                "Search",
                key="browse_q",
                placeholder="\U0001f50d  Title, company, location, keyword\u2026",
                label_visibility="collapsed",
            )
        with r1c2:
            st.selectbox(
                "Country",
                ["All countries", "US", "GB"],
                key="browse_country",
                label_visibility="collapsed",
            )
        with r1c3:
            st.selectbox(
                "Sort",
                ["Newest first", "Salary: High \u2192 Low", "Salary: Low \u2192 High"],
                key="browse_sort",
                label_visibility="collapsed",
            )

        r2c1, r2c2, r2c3, r2c4 = st.columns([1, 1, 1, 1])
        with r2c1:
            st.selectbox(
                "Seniority",
                ["All seniority", "junior", "mid", "senior", "lead", "staff", "director"],
                key="browse_seniority",
            )
        with r2c2:
            st.selectbox(
                "Work type",
                ["All types", "remote", "hybrid", "onsite"],
                key="browse_remote",
            )
        with r2c3:
            st.selectbox(
                "Salary",
                ["Any salary", "Under $80k", "$80k \u2013 $120k",
                 "$120k \u2013 $160k", "$160k+"],
                key="browse_salary",
            )
        with r2c4:
            st.button(
                "\u2715  Clear filters",
                on_click=_clear_filters,
                use_container_width=True,
            )

    # ── Read current filter values ────────────────────────────────────────────
    search   = _s(st.session_state.get("browse_q"))
    country  = _s(st.session_state.get("browse_country"), "All countries")
    sort_lbl = _s(st.session_state.get("browse_sort"),    "Newest first")
    seniority = _s(st.session_state.get("browse_seniority"), "All seniority")
    remote   = _s(st.session_state.get("browse_remote"),  "All types")
    salary_f = _s(st.session_state.get("browse_salary"),  "Any salary")

    sort_map = {
        "Newest first":              "newest",
        "Salary: High \u2192 Low": "salary_high",
        "Salary: Low \u2192 High": "salary_low",
    }
    sort_key = sort_map.get(sort_lbl, "newest")

    # ── Detect filter change → reset to page 1 ────────────────────────────────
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

    # ── Results header ─────────────────────────────────────────────────────────
    st.divider()
    col_count, col_pg, _ = st.columns([2, 1, 4])

    has_filters = (
        search
        or country != "All countries"
        or seniority != "All seniority"
        or remote != "All types"
        or salary_f != "Any salary"
    )
    with col_count:
        if has_filters:
            st.markdown(
                f'<p style="font-size:13px;color:{TEXT_SECONDARY};margin:6px 0;">'
                f'<b style="color:{TEXT_PRIMARY};">{total:,}</b> jobs match your filters</p>',
                unsafe_allow_html=True,
            )
        else:
            st.metric("Total Jobs", f"{total:,}")

    if total == 0 or page_df.empty:
        st.warning(
            "No jobs match your current filters. Try broadening the search.",
            icon="\u26a0\ufe0f",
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
            st.markdown(_render_card(job, search_term=search), unsafe_allow_html=True)
            with st.expander(
                "\u25b8  Details \u00b7 Skills \u00b7 Save", expanded=False
            ):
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
