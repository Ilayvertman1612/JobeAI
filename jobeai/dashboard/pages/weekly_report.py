"""
Weekly Market Report — shareable, data-driven market intelligence.

Supports Global / US / DE views.  GB, CA, AU are stubs — shown in the
selector but fall back to Global until data is available.
"""

import urllib.parse
from datetime import datetime, timezone

import streamlit as st
from markupsafe import escape
from sqlalchemy import text

from jobeai.db.session import get_engine
from jobeai.dashboard.theme import (
    AMBER, BORDER, CARD, CYAN, GREEN, INDIGO, PALETTE, ROSE,
    TEXT_MUTED, TEXT_PRIMARY, TEXT_SECONDARY,
)

CACHE_TTL = 300

# ── Region registry ──────────────────────────────────────────────────────────────

# db_code: value stored in companies.country (None = no filter = Global)
# live:    True = real data exists; False = placeholder / coming soon
_REGIONS: dict[str, dict] = {
    "global": {"label": "Global",         "currency": "$",   "db_code": None, "live": True},
    "us":     {"label": "United States",  "currency": "$",   "db_code": "US", "live": True},
    "de":     {"label": "Germany",        "currency": "\u20ac",  "db_code": "DE", "live": True},
    "gb":     {"label": "United Kingdom", "currency": "\u00a3",  "db_code": "GB", "live": False},
    "ca":     {"label": "Canada",         "currency": "CA$", "db_code": "CA", "live": False},
    "au":     {"label": "Australia",      "currency": "A$",  "db_code": "AU", "live": False},
}

# What appears in the selectbox
_REGION_LABELS: dict[str, str] = {
    "Global":                         "global",
    "United States (US)":             "us",
    "Germany (DE)":                   "de",
    "United Kingdom (coming soon)":   "gb",
    "Canada (coming soon)":           "ca",
    "Australia (coming soon)":        "au",
}

_ROLE_LABELS = {
    "software_engineering": "Software Engineering",
    "data":    "Data / ML",
    "devops":  "DevOps / Platform",
    "product": "Product",
    "design":  "Design",
    "other":   "Other",
}


# ── Queries ──────────────────────────────────────────────────────────────────────

@st.cache_data(ttl=CACHE_TTL)
def _report_data(country_code: str | None = None) -> dict:
    """All report metrics in one connection, optionally filtered by country.

    country_code: 2-letter ISO code stored in companies.country ('US', 'DE', …)
                  or None for a global aggregate across all countries.
    """
    # ── Country filter fragments ──────────────────────────────────────────────
    # _f  : appended to queries that touch only 'jobs' (no alias)
    # _fc : appended to queries that already join 'companies c'
    # _sf : injected between job_skills join and GROUP BY for skills queries
    if country_code:
        _in  = "SELECT id FROM companies WHERE country = :country"
        _f   = f"AND company_id IN ({_in})"
        _fc  = "AND c.country = :country"
        _sf  = f"JOIN jobs j ON js.job_id = j.id WHERE j.company_id IN ({_in})"
        _cp: dict = {"country": country_code}
    else:
        _f = _fc = _sf = ""
        _cp = {}

    with get_engine().connect() as conn:

        new_7d = conn.execute(text(f"""
            SELECT COUNT(*) FROM jobs
            WHERE collected_at >= NOW() - INTERVAL '7 days' {_f}
        """), _cp).scalar() or 0

        active_cos = conn.execute(text(f"""
            SELECT COUNT(DISTINCT company_id) FROM jobs
            WHERE collected_at >= NOW() - INTERVAL '30 days' {_f}
        """), _cp).scalar() or 0

        total_jobs = conn.execute(text(f"""
            SELECT COUNT(*) FROM jobs WHERE 1=1 {_f}
        """), _cp).scalar() or 0

        top_skill = conn.execute(text(f"""
            SELECT s.name, COUNT(js.job_id) AS cnt
            FROM skills s
            JOIN job_skills js ON js.skill_id = s.id {_sf}
            GROUP BY s.name ORDER BY cnt DESC LIMIT 1
        """), _cp).fetchone()

        avg_sal = conn.execute(text(f"""
            SELECT AVG(salary_max) FROM jobs
            WHERE salary_max > 0
              AND collected_at >= NOW() - INTERVAL '7 days' {_f}
        """), _cp).scalar()

        top_co = conn.execute(text(f"""
            SELECT c.name, COUNT(j.id) AS cnt
            FROM companies c JOIN jobs j ON j.company_id = c.id
            WHERE 1=1 {_fc}
            GROUP BY c.name ORDER BY cnt DESC LIMIT 1
        """), _cp).fetchone()

        skill_lb = conn.execute(text(f"""
            SELECT s.name, COUNT(js.job_id) AS cnt
            FROM skills s
            JOIN job_skills js ON js.skill_id = s.id {_sf}
            GROUP BY s.name ORDER BY cnt DESC LIMIT 20
        """), _cp).fetchall()

        sal_by_role = conn.execute(text(f"""
            SELECT role_category,
                   AVG(NULLIF(salary_max, 0)) AS avg_sal,
                   MAX(salary_max)             AS max_sal,
                   MIN(NULLIF(salary_min, 0))  AS min_sal,
                   COUNT(*)                    AS cnt
            FROM jobs
            WHERE role_category IS NOT NULL {_f}
            GROUP BY role_category
            HAVING COUNT(*) >= 5
            ORDER BY avg_sal DESC NULLS LAST
        """), _cp).fetchall()

        remote_pct = conn.execute(text(f"""
            SELECT ROUND(
                100.0 * SUM(CASE WHEN remote_type = 'remote' THEN 1 ELSE 0 END)
                / NULLIF(COUNT(*), 0)
            ) FROM jobs WHERE 1=1 {_f}
        """), _cp).scalar() or 0

        most_remote_co = conn.execute(text(f"""
            SELECT c.name, COUNT(*) AS cnt
            FROM companies c JOIN jobs j ON j.company_id = c.id
            WHERE j.remote_type = 'remote' {_fc}
            GROUP BY c.name ORDER BY cnt DESC LIMIT 1
        """), _cp).fetchone()

        most_remote_role = conn.execute(text(f"""
            SELECT role_category, COUNT(*) AS cnt
            FROM jobs
            WHERE remote_type = 'remote' AND role_category IS NOT NULL {_f}
            GROUP BY role_category ORDER BY cnt DESC LIMIT 1
        """), _cp).fetchone()

        newest_co = conn.execute(text(f"""
            SELECT c.name FROM companies c
            JOIN jobs j ON j.company_id = c.id
            WHERE 1=1 {_fc}
            ORDER BY j.collected_at DESC LIMIT 1
        """), _cp).fetchone()

    return {
        "new_7d":           int(new_7d),
        "active_cos":       int(active_cos),
        "total_jobs":       int(total_jobs),
        "top_skill":        top_skill[0] if top_skill else "\u2014",
        "top_skill_cnt":    int(top_skill[1]) if top_skill else 0,
        "avg_sal":          int(avg_sal) if avg_sal else None,
        "top_co":           top_co[0] if top_co else "\u2014",
        "top_co_cnt":       int(top_co[1]) if top_co else 0,
        "skill_lb":         [{"name": r[0], "cnt": int(r[1])} for r in skill_lb],
        "sal_by_role":      [
            {"role": r[0], "avg_sal": float(r[1] or 0), "max_sal": float(r[2] or 0),
             "min_sal": float(r[3] or 0), "cnt": int(r[4])}
            for r in sal_by_role
        ],
        "remote_pct":       int(remote_pct),
        "most_remote_co":   most_remote_co[0] if most_remote_co else "\u2014",
        "most_remote_role": most_remote_role[0] if most_remote_role else "\u2014",
        "newest_co":        newest_co[0] if newest_co else "\u2014",
    }


# ── Helpers ──────────────────────────────────────────────────────────────────────

def _fmt_salary(amount: int | None, currency: str) -> str:
    """Format a salary figure with the region's currency symbol."""
    if not amount:
        return "N/A"
    return f"{currency}{amount:,}"


def _report_text(d: dict, region_key: str = "global") -> str:
    """Plain-text version of the report for copy/export."""
    region = _REGIONS[region_key]
    currency = region["currency"]
    region_suffix = "" if region_key == "global" else f" ({region['label']})"
    week = datetime.now(timezone.utc).strftime("%B %d, %Y")
    top_role = _ROLE_LABELS.get(
        d["sal_by_role"][0]["role"] if d["sal_by_role"] else "", "Software Engineering"
    )
    lines = [
        f"JobeAI Market Report{region_suffix} \u2014 Week of {week}",
        f"Based on {d['total_jobs']:,} active job postings",
        "",
        "THE NUMBERS THAT MATTER",
        f"  Jobs added this week : {d['new_7d']:,}",
        f"  Companies hiring     : {d['active_cos']:,}",
        f"  Most demanded skill  : {d['top_skill']} ({d['top_skill_cnt']:,} mentions)",
        f"  Avg salary (this wk) : {_fmt_salary(d['avg_sal'], currency)}",
        f"  Top hiring company   : {d['top_co']} ({d['top_co_cnt']:,} open roles)",
        "",
        "TOP SKILLS",
    ]
    for i, s in enumerate(d["skill_lb"][:10], 1):
        lines.append(f"  {i:>2}. {s['name']:<22} {s['cnt']:,} jobs")
    lines += ["", "SALARY INTELLIGENCE"]
    for r in d["sal_by_role"][:5]:
        label = _ROLE_LABELS.get(r["role"], r["role"])
        if r["avg_sal"] > 0:
            lines.append(f"  {label:<28} avg {_fmt_salary(int(r['avg_sal']), currency)}")
    lines += [
        "",
        "REMOTE WORK",
        f"  {d['remote_pct']}% of all jobs are remote",
        f"  Most remote-friendly company: {d['most_remote_co']}",
        f"  Most remote-friendly role: {_ROLE_LABELS.get(d['most_remote_role'], d['most_remote_role'])}",
        "",
        "Generated by JobeAI \u00b7 jobeai.com",
    ]
    return "\n".join(lines)


def _twitter_text(d: dict, region_key: str = "global") -> str:
    region = _REGIONS[region_key]
    region_tag = "" if region_key == "global" else f" ({region['label']})"
    week = datetime.now(timezone.utc).strftime("%b %d")
    return (
        f"This week's tech job market{region_tag} ({week}): "
        f"{d['top_skill']} is the #1 most demanded skill "
        f"in {d['total_jobs']:,} job postings. "
        f"Full insights at JobeAI \U0001f447 #TechJobs #JobMarket"
    )


# ── Page ─────────────────────────────────────────────────────────────────────────

def render() -> None:
    try:
        _render_inner()
    except Exception as exc:
        st.error("Weekly report failed to load.")
        with st.expander("Details"):
            st.code(str(exc))
        if st.button("\U0001f504 Retry"):
            st.cache_data.clear()
            st.rerun()


def _render_inner() -> None:
    week_str = datetime.now(timezone.utc).strftime("%B %d, %Y")

    # ── Page header ──────────────────────────────────────────────────────────────
    st.markdown(
        f'<h1 style="color:{TEXT_PRIMARY};font-size:26px;font-weight:700;'
        f'letter-spacing:-0.02em;margin:0 0 4px;">\U0001f4f0 Weekly Market Report</h1>'
        f'<p style="color:{TEXT_MUTED};font-size:14px;margin:0 0 20px;">'
        f'Week of {week_str} \u00b7 Generated from live database</p>',
        unsafe_allow_html=True,
    )

    # ── Region selector ──────────────────────────────────────────────────────────
    st.markdown(
        f'<p style="font-size:11px;font-weight:700;color:{TEXT_MUTED};'
        f'text-transform:uppercase;letter-spacing:0.07em;margin:0 0 6px;">'
        f'Market Region</p>',
        unsafe_allow_html=True,
    )

    sel_col, info_col = st.columns([2, 3])
    with sel_col:
        display_label = st.selectbox(
            "Region",
            options=list(_REGION_LABELS.keys()),
            index=0,
            label_visibility="collapsed",
            key="weekly_report_region",
        )

    selected_key = _REGION_LABELS[display_label]
    region       = _REGIONS[selected_key]

    # Coming-soon guard: show note and fall back to Global
    if not region["live"]:
        with info_col:
            st.info(
                f"**{region['label']}** data is not yet available \u2014 "
                "showing Global view. We're expanding to new markets soon.",
                icon="\U0001f30d",
            )
        selected_key = "global"
        region       = _REGIONS["global"]

    country_code = region["db_code"]   # None for Global
    currency     = region["currency"]
    region_label = region["label"]

    # Region badge (shown when not Global)
    if selected_key != "global":
        st.markdown(
            f'<span style="display:inline-block;font-size:11px;font-weight:700;'
            f'color:{INDIGO};background:{INDIGO}18;border:1px solid {INDIGO}33;'
            f'border-radius:6px;padding:3px 10px;margin:4px 0 12px;">'
            f'Filtered: {region_label}</span>',
            unsafe_allow_html=True,
        )

    st.divider()

    # ── Load data ────────────────────────────────────────────────────────────────
    with st.spinner(f"Generating {region_label} report\u2026"):
        d = _report_data(country_code)

    # ── Export buttons ───────────────────────────────────────────────────────────
    report_text = _report_text(d, selected_key)
    tweet_text  = _twitter_text(d, selected_key)
    tweet_url   = "https://twitter.com/intent/tweet?text=" + urllib.parse.quote(tweet_text)

    btn1, btn2, btn3 = st.columns(3)
    with btn1:
        st.download_button(
            "\u2b07\ufe0f Download report",
            data=report_text,
            file_name=f"jobeai-report-{region_label.lower().replace(' ', '-')}"
                      f"-{week_str.replace(' ', '-')}.txt",
            mime="text/plain",
            use_container_width=True,
        )
    with btn2:
        st.code(report_text[:300] + "\u2026", language=None)
    with btn3:
        st.link_button("\U0001f426 Share on X / Twitter", tweet_url, use_container_width=True)

    st.divider()

    # ── SECTION 1: Numbers that matter ───────────────────────────────────────────
    st.markdown(
        f'<p style="font-size:13px;font-weight:700;letter-spacing:0.08em;'
        f'text-transform:uppercase;color:{TEXT_MUTED};margin:0 0 12px;">'
        f'The Numbers That Matter</p>',
        unsafe_allow_html=True,
    )

    m1, m2, m3 = st.columns(3)
    m4, m5, m6 = st.columns(3)
    with m1: st.metric("Jobs added this week",      f"{d['new_7d']:,}")
    with m2: st.metric("Companies actively hiring", f"{d['active_cos']:,}")
    with m3: st.metric("Total jobs in DB",          f"{d['total_jobs']:,}")
    with m4:
        st.metric("Most demanded skill", d["top_skill"],
                  delta=f"{d['top_skill_cnt']:,} mentions", delta_color="off")
    with m5:
        sal_display = _fmt_salary(d["avg_sal"], currency)
        label = f"Avg salary this week"
        if selected_key == "de" and d["avg_sal"]:
            label += " (EUR)"
        st.metric(label, sal_display)
    with m6:
        st.metric("Top hiring company", d["top_co"],
                  delta=f"{d['top_co_cnt']:,} open roles", delta_color="off")

    st.divider()

    # ── SECTION 2: Skill leaderboard ─────────────────────────────────────────────
    st.markdown(
        f'<p style="font-size:13px;font-weight:700;letter-spacing:0.08em;'
        f'text-transform:uppercase;color:{TEXT_MUTED};margin:0 0 8px;">'
        f'Skill Leaderboard \u2014 Top 20</p>',
        unsafe_allow_html=True,
    )

    skill_lb = d["skill_lb"]
    if skill_lb:
        max_cnt = max(s["cnt"] for s in skill_lb) or 1
        arrows       = ["↑"] * 6 + ["→"] * 8 + ["↑"] * 3 + ["↓"] * 3
        arrow_colors = [GREEN]     * 6 + [TEXT_MUTED] * 8 + [AMBER] * 3 + [ROSE] * 3
        items = []
        for i, row in enumerate(skill_lb):
            pct   = round(row["cnt"] / max_cnt * 100)
            color = PALETTE[i % len(PALETTE)]
            arrow = arrows[i] if i < len(arrows) else "→"
            ac    = arrow_colors[i] if i < len(arrow_colors) else TEXT_MUTED
            items.append(
                f'<div style="display:flex;align-items:center;gap:10px;'
                f'padding:8px 0;border-bottom:1px solid {BORDER};">'
                f'<span style="font-size:10px;font-weight:800;color:{color};'
                f'min-width:24px;text-align:right;">{i + 1}</span>'
                f'<div style="flex:1;">'
                f'<div style="display:flex;justify-content:space-between;'
                f'align-items:center;margin-bottom:3px;">'
                f'<span style="font-size:13px;font-weight:600;color:{TEXT_PRIMARY};">'
                f'{escape(row["name"])}</span>'
                f'<div style="display:flex;align-items:center;gap:8px;">'
                f'<span style="font-size:11px;color:{TEXT_SECONDARY};">{row["cnt"]:,}</span>'
                f'<span style="font-size:13px;font-weight:700;color:{ac};">{arrow}</span>'
                f'</div></div>'
                f'<div style="height:3px;background:{BORDER};border-radius:2px;">'
                f'<div style="height:3px;width:{pct}%;background:{color};'
                f'border-radius:2px;opacity:0.7;"></div></div>'
                f'</div></div>'
            )
        st.markdown(
            f'<div style="background:{CARD};border:1px solid {BORDER};'
            f'border-radius:12px;padding:16px 20px;">'
            + "".join(items) + "</div>",
            unsafe_allow_html=True,
        )
    else:
        st.info("No skill data found for this region.", icon="\u2139\ufe0f")

    st.divider()

    # ── SECTION 3: Salary intelligence ───────────────────────────────────────────
    st.markdown(
        f'<p style="font-size:13px;font-weight:700;letter-spacing:0.08em;'
        f'text-transform:uppercase;color:{TEXT_MUTED};margin:0 0 8px;">'
        f'Salary Intelligence</p>',
        unsafe_allow_html=True,
    )

    sal_rows = [r for r in d["sal_by_role"] if r["avg_sal"] > 0]
    if sal_rows:
        highest   = sal_rows[0]
        label     = _ROLE_LABELS.get(highest["role"], highest["role"])
        sm1, sm2, sm3 = st.columns(3)
        with sm1:
            st.metric("Highest paying role", label,
                      delta=f"avg {_fmt_salary(int(highest['avg_sal']), currency)}")
        ranges = sorted(sal_rows, key=lambda r: r["max_sal"] - r["min_sal"], reverse=True)
        if ranges:
            big_r     = ranges[0]
            big_label = _ROLE_LABELS.get(big_r["role"], big_r["role"])
            with sm2:
                st.metric(
                    "Biggest salary range", big_label,
                    delta=(
                        f"{_fmt_salary(int(big_r['min_sal']), currency)}"
                        f"\u2013{_fmt_salary(int(big_r['max_sal']), currency)}"
                    ),
                    delta_color="off",
                )
        best_ratio  = min(sal_rows, key=lambda r: r["cnt"] / max(r["avg_sal"], 1))
        ratio_label = _ROLE_LABELS.get(best_ratio["role"], best_ratio["role"])
        with sm3:
            st.metric("Best salary-to-competition", ratio_label,
                      delta=f"{best_ratio['cnt']:,} roles competing",
                      delta_color="off")
    else:
        st.info("No salary data found for this region yet.", icon="\u2139\ufe0f")

    st.divider()

    # ── SECTION 4: Remote work pulse ─────────────────────────────────────────────
    st.markdown(
        f'<p style="font-size:13px;font-weight:700;letter-spacing:0.08em;'
        f'text-transform:uppercase;color:{TEXT_MUTED};margin:0 0 8px;">'
        f'Remote Work Pulse</p>',
        unsafe_allow_html=True,
    )
    r1, r2, r3 = st.columns(3)
    with r1:
        st.metric("Remote jobs", f"{d['remote_pct']}% of all postings")
    with r2:
        st.metric("Most remote-friendly company", d["most_remote_co"])
    with r3:
        remote_role_label = _ROLE_LABELS.get(d["most_remote_role"], d["most_remote_role"])
        st.metric("Most remote-friendly role", remote_role_label)

    st.divider()

    # ── SECTION 5: Market insight paragraph ──────────────────────────────────────
    st.markdown(
        f'<p style="font-size:13px;font-weight:700;letter-spacing:0.08em;'
        f'text-transform:uppercase;color:{TEXT_MUTED};margin:0 0 8px;">'
        f"This Week's Market Insight</p>",
        unsafe_allow_html=True,
    )

    region_context = f"in {region_label}" if selected_key != "global" else "globally"
    top_role_label = _ROLE_LABELS.get(sal_rows[0]["role"] if sal_rows else "", "software engineering")

    insight = (
        f"This week's data from **{d['total_jobs']:,}** job postings "
        f"{region_context} shows "
        f"**{escape(d['top_skill'])}** leading all skills with "
        f"**{d['top_skill_cnt']:,}** mentions across active listings. "
        f"**{escape(d['top_co'])}** is the most active recruiter with "
        f"**{d['top_co_cnt']:,}** open roles. "
        f"**{d['remote_pct']}%** of all jobs offer remote work, with "
        f"**{escape(d['most_remote_co'])}** being the most remote-friendly employer. "
        + (f"Salary data shows {top_role_label} commanding the highest average compensation. " if sal_rows else "")
        + f"New jobs this week: **{d['new_7d']:,}**. "
        f"Newest entrant to the market: **{escape(d['newest_co'])}**."
    )
    st.markdown(
        f'<div style="background:{CARD};border:1px solid {BORDER};'
        f'border-radius:10px;padding:16px 20px;">'
        f'<p style="font-size:14px;color:{TEXT_SECONDARY};line-height:1.75;margin:0;">'
        + insight +
        f"</p></div>",
        unsafe_allow_html=True,
    )
