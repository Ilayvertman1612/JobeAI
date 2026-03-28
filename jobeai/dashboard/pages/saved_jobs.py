"""
Saved Jobs page — personal job shortlist.

Jobs are saved from the Browse page and stored in session_state.
Exports the shortlist to CSV with one click.
"""

import io

import pandas as pd
import streamlit as st
from markupsafe import escape

from jobeai.dashboard.theme import (
    BORDER, CARD, GREEN, INDIGO,
    PALETTE, REMOTE_COLORS, SENIORITY_COLORS,
    TEXT_MUTED, TEXT_PRIMARY, TEXT_SECONDARY,
    page_header,
)


def _init() -> None:
    if "saved_jobs" not in st.session_state:
        st.session_state["saved_jobs"] = {}


def _badge(text: str, color: str) -> str:
    return (
        f'<span style="font-size:11px;font-weight:600;color:{color};'
        f'background:rgba(0,0,0,.3);border:1px solid {color}30;'
        f'border-radius:20px;padding:2px 9px;margin-right:6px;">'
        f"{text}</span>"
    )


def _circle(company: str) -> str:
    initial = company[0].upper() if company else "?"
    color = PALETTE[abs(hash(company)) % len(PALETTE)]
    return (
        f'<div style="width:40px;height:40px;border-radius:10px;flex-shrink:0;'
        f"background:{color}20;border:1px solid {color}40;"
        f"display:flex;align-items:center;justify-content:center;"
        f'font-size:15px;font-weight:800;color:{color};">{initial}</div>'
    )


def _salary_tag(job: dict) -> str:
    sal_min = job.get("salary_min")
    if sal_min and float(sal_min or 0) > 0:
        sal_max = job.get("salary_max") or sal_min
        return (
            f'<span style="font-size:14px;font-weight:700;color:{GREEN};">'
            f"${int(float(sal_min)):,}\u2013${int(float(sal_max)):,}</span>"
        )
    return f'<span style="font-size:12px;color:{TEXT_MUTED};">Salary not disclosed</span>'


def render() -> None:
    _init()

    st.title("🔖 Saved Jobs")
    st.caption("Your personal shortlist — persisted for this session")
    st.divider()

    saved: dict = st.session_state["saved_jobs"]

    if not saved:
        st.info(
            "No jobs saved yet. Browse jobs and click **\U0001f4be Save** on any listing.",
            icon="\U0001f516",
        )
        return

    # ── Toolbar ───────────────────────────────────────────────────────────────
    col_count, col_export, col_clear, _ = st.columns([1, 1, 1, 4])

    with col_count:
        st.metric("Saved", len(saved))

    with col_export:
        rows = [
            {
                "Title":      job.get("title", ""),
                "Company":    job.get("company", ""),
                "Location":   job.get("location", ""),
                "Seniority":  job.get("seniority", ""),
                "Work Type":  job.get("remote_type", ""),
                "Salary Min": job.get("salary_min", ""),
                "Salary Max": job.get("salary_max", ""),
                "URL":        url,
            }
            for url, job in saved.items()
        ]
        buf = io.StringIO()
        pd.DataFrame(rows).to_csv(buf, index=False)
        st.download_button(
            "\u2b07 Export CSV",
            data=buf.getvalue(),
            file_name="jobeai_saved_jobs.csv",
            mime="text/csv",
            use_container_width=True,
        )

    with col_clear:
        if st.button("\U0001f5d1 Clear All", use_container_width=True):
            st.session_state["saved_jobs"] = {}
            st.rerun()

    st.divider()

    # ── Job cards ─────────────────────────────────────────────────────────────
    to_remove = None

    for url, job in list(saved.items()):
        sen     = str(job.get("seniority") or "")
        rem     = str(job.get("remote_type") or "")
        company = str(job.get("company") or "Unknown")

        badges = ""
        if sen and sen.lower() not in ("none", "unspecified", "nan"):
            badges += _badge(sen.title(), SENIORITY_COLORS.get(sen.lower(), TEXT_MUTED))
        if rem and rem.lower() not in ("none", "unspecified", "nan"):
            badges += _badge(rem.title(), REMOTE_COLORS.get(rem.lower(), TEXT_MUTED))

        desc    = str(job.get("description", "") or "")
        snippet = (desc[:220] + "\u2026") if len(desc) > 220 else desc

        st.markdown(
            f"""
            <div style="background:{CARD};border:1px solid {BORDER};
                        border-radius:12px;padding:18px 22px;margin-bottom:4px;">
                <div style="display:flex;gap:14px;align-items:flex-start;">
                    {_circle(company)}
                    <div style="flex:1;min-width:0;">
                        <div style="display:flex;justify-content:space-between;
                                    align-items:flex-start;flex-wrap:wrap;gap:8px;">
                            <div>
                                <p style="font-size:16px;font-weight:700;
                                           color:{TEXT_PRIMARY};margin:0 0 4px;">
                                    {escape(str(job.get('title', '')))}{badges}</p>
                                <p style="font-size:13px;color:{TEXT_SECONDARY};margin:0;">
                                    <b style="color:{TEXT_PRIMARY};">{escape(company)}</b>
                                    &nbsp;&middot;&nbsp;{escape(str(job.get('location', '')))}
                                </p>
                            </div>
                            <div style="text-align:right;">{_salary_tag(job)}</div>
                        </div>
                        <p style="font-size:13px;color:{TEXT_MUTED};
                                  margin:10px 0 12px;line-height:1.65;
                                  border-left:2px solid {BORDER};padding-left:12px;">
                            {escape(snippet)}</p>
                        <a href="{escape(str(url))}" target="_blank"
                           style="font-size:12px;font-weight:500;color:{INDIGO};
                                  text-decoration:none;border:1px solid {INDIGO}33;
                                  border-radius:7px;padding:5px 14px;">
                            View posting &rarr;</a>
                    </div>
                </div>
            </div>""",
            unsafe_allow_html=True,
        )

        if st.button("\U0001f5d1 Remove", key=f"rm_{abs(hash(url))}"):
            to_remove = url

    if to_remove:
        del st.session_state["saved_jobs"][to_remove]
        st.rerun()
