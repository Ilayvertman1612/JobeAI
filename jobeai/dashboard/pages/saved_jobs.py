"""
Saved Jobs — Application Tracker.

Turns JobeAI from a research tool into a daily workflow tool.
Jobs are saved from the Browse page and tracked through the hiring pipeline.
Status + notes stored in session_state (no DB required).
"""

import logging

import streamlit as st
from markupsafe import escape

from jobeai.dashboard.theme import page_header

logger = logging.getLogger(__name__)

# ── Status config: (icon, text_color, bg_color, border_color) ────────────────
STATUS_CONFIG = {
    "saved":     ("📋", "#78716C", "#F0ECE4", "#E7E3DC"),
    "applied":   ("📤", "#1E40AF", "#EFF6FF", "#BFDBFE"),
    "interview": ("📞", "#B45309", "#FFFBEB", "#FDE68A"),
    "offer":     ("🎉", "#1D6B48", "#F0FDF4", "#BBF7D0"),
    "rejected":  ("❌", "#C8102E", "#FFF5F5", "#FEE2E2"),
}

STATUS_LABELS = {k: f"{v[0]} {k.title()}" for k, v in STATUS_CONFIG.items()}


def _migrate_saved_jobs() -> None:
    """
    Migrate any old saved_jobs format to the new metadata structure.

    Old formats handled:
      - list of job dicts (never actually used, but spec calls for it)
      - dict keyed by URL with raw job dict values (previous implementation)
    New format: dict keyed by str(job_id) with {'job', 'status', 'notes', 'saved_at'} values.
    """
    from datetime import datetime

    old = st.session_state.get("saved_jobs", {})

    if isinstance(old, list):
        new: dict = {}
        for job in old:
            jid = str(job.get("id", id(job)))
            new[jid] = {
                "job": job,
                "status": "saved",
                "notes": "",
                "saved_at": datetime.now(),
            }
        st.session_state["saved_jobs"] = new
        return

    if not isinstance(old, dict) or not old:
        return

    # Check whether values are already in new format (have a 'job' key)
    needs_migration = any(
        not isinstance(v, dict) or "job" not in v
        for v in old.values()
    )
    if not needs_migration:
        return

    new = {}
    for key, val in old.items():
        if isinstance(val, dict) and "job" in val:
            # Already new format — re-key by job id
            jid = str(val["job"].get("id", key))
            new[jid] = val
        else:
            # Old URL-keyed format: val is the raw job dict
            job = val if isinstance(val, dict) else {}
            jid = str(job.get("id", key))
            new[jid] = {
                "job": job,
                "status": "saved",
                "notes": "",
                "saved_at": datetime.now(),
            }
    st.session_state["saved_jobs"] = new


def _render_content() -> None:
    from jobeai.dashboard.pages.browse_jobs import render_job_card

    page_header("My Applications", "Track every job from saved to offer", "📋")

    _migrate_saved_jobs()
    saved: dict = st.session_state.get("saved_jobs", {})

    # ── Empty state ───────────────────────────────────────────────────────────
    if not saved:
        st.markdown(
            """
<div style="text-align:center;padding:64px 24px;
            background:#fff;border:1px solid #E7E3DC;
            border-radius:12px;margin-top:16px;">
  <div style="font-size:48px;margin-bottom:16px;">📋</div>
  <h3 style="font-family:'Playfair Display',Georgia,serif;
             font-size:20px;font-weight:700;
             color:#1C1917;margin:0 0 8px;">
    No saved jobs yet
  </h3>
  <p style="color:#78716C;font-size:14px;
            margin:0 0 20px;max-width:340px;
            margin-left:auto;margin-right:auto;">
    Browse real jobs and save the ones that look interesting.
    Then track each application right here.
  </p>
</div>
            """,
            unsafe_allow_html=True,
        )
        return

    # ── Summary stats ─────────────────────────────────────────────────────────
    counts: dict = {}
    for item in saved.values():
        s = item.get("status", "saved")
        counts[s] = counts.get(s, 0) + 1

    total = len(saved)
    stats_html = f"""
<div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:20px;">
  <div style="background:#fff;border:1px solid #E7E3DC;
              border-radius:8px;padding:10px 16px;
              text-align:center;min-width:80px;">
    <div style="font-family:'DM Mono',monospace;font-size:20px;
                font-weight:700;color:#1C1917;">{total}</div>
    <div style="font-size:10px;color:#78716C;margin-top:2px;">Total</div>
  </div>
  <div style="background:#EFF6FF;border:1px solid #BFDBFE;
              border-radius:8px;padding:10px 16px;
              text-align:center;min-width:80px;">
    <div style="font-family:'DM Mono',monospace;font-size:20px;
                font-weight:700;color:#1E40AF;">{counts.get("applied", 0)}</div>
    <div style="font-size:10px;color:#1E40AF;margin-top:2px;">Applied</div>
  </div>
  <div style="background:#FFFBEB;border:1px solid #FDE68A;
              border-radius:8px;padding:10px 16px;
              text-align:center;min-width:80px;">
    <div style="font-family:'DM Mono',monospace;font-size:20px;
                font-weight:700;color:#B45309;">{counts.get("interview", 0)}</div>
    <div style="font-size:10px;color:#B45309;margin-top:2px;">Interviews</div>
  </div>
  <div style="background:#F0FDF4;border:1px solid #BBF7D0;
              border-radius:8px;padding:10px 16px;
              text-align:center;min-width:80px;">
    <div style="font-family:'DM Mono',monospace;font-size:20px;
                font-weight:700;color:#1D6B48;">{counts.get("offer", 0)}</div>
    <div style="font-size:10px;color:#1D6B48;margin-top:2px;">Offers</div>
  </div>
</div>
    """
    st.markdown(stats_html, unsafe_allow_html=True)

    # ── Filter + clear-all row ────────────────────────────────────────────────
    filter_col, _, clear_col = st.columns([2, 4, 1])

    with filter_col:
        status_options = ["All"] + list(STATUS_CONFIG.keys())
        filter_status = st.selectbox(
            "Filter by status",
            options=status_options,
            format_func=lambda s: "All statuses" if s == "All" else STATUS_LABELS[s],
            label_visibility="collapsed",
            key="tracker_filter",
        )

    with clear_col:
        if st.button("🗑 Clear All", use_container_width=True):
            st.session_state["saved_jobs"] = {}
            st.rerun()

    # ── Job cards ─────────────────────────────────────────────────────────────
    for jid, item in list(saved.items()):
        job    = item.get("job", {})
        status = item.get("status", "saved")

        if filter_status != "All" and status != filter_status:
            continue

        icon, color, bg, border_color = STATUS_CONFIG.get(status, STATUS_CONFIG["saved"])

        # Date-saved metadata strip
        saved_at = item.get("saved_at")
        if saved_at:
            from datetime import datetime
            now = datetime.now()
            try:
                delta = now - saved_at
                days  = delta.days
                when  = "Today" if days == 0 else (f"{days}d ago" if days < 30 else f"{days // 30}mo ago")
            except Exception:
                when = ""
        else:
            when = ""

        # Status-colored top strip
        st.markdown(
            f'<div style="display:flex;align-items:center;gap:8px;'
            f'background:{bg};border:1px solid {border_color};'
            f'border-radius:8px 8px 0 0;padding:6px 14px;'
            f'font-size:11px;font-weight:600;color:{color};">'
            f'<span>{icon} {status.title()}</span>'
            f'{"<span style=\\'margin-left:auto;font-weight:400;color:#A8A29E;\\'>" + when + "</span>" if when else ""}'
            f"</div>",
            unsafe_allow_html=True,
        )

        # Job card (reuse browse_jobs card component — CSS already global)
        st.markdown(
            render_job_card(job).replace(
                '<div class="jc">', '<div class="jc" style="border-top:none;border-radius:0 0 8px 8px;margin-bottom:0;">'
            ),
            unsafe_allow_html=True,
        )

        # Status + notes + remove row
        col1, col2, col3 = st.columns([2, 3, 1])

        with col1:
            new_status = st.selectbox(
                "Status",
                options=list(STATUS_CONFIG.keys()),
                index=list(STATUS_CONFIG.keys()).index(status),
                key=f"status_{jid}",
                label_visibility="collapsed",
                format_func=lambda s: STATUS_LABELS[s],
            )
            if new_status != status:
                st.session_state["saved_jobs"][jid]["status"] = new_status
                st.rerun()

        with col2:
            notes = st.text_input(
                "Notes",
                value=item.get("notes", ""),
                placeholder="Add notes — interview date, contact name…",
                key=f"notes_{jid}",
                label_visibility="collapsed",
            )
            if notes != item.get("notes", ""):
                st.session_state["saved_jobs"][jid]["notes"] = notes

        with col3:
            if st.button("Remove", key=f"remove_{jid}", type="secondary"):
                del st.session_state["saved_jobs"][jid]
                st.rerun()

        st.markdown('<div style="height:12px;"></div>', unsafe_allow_html=True)


def render() -> None:
    try:
        _render_content()
    except Exception as e:
        logger.error("saved_jobs render error: %s", e, exc_info=True)
        st.markdown(
            f"""
        <div style="text-align:center;padding:64px 24px;">
          <div style="font-size:48px;margin-bottom:16px;">⚠️</div>
          <h3 style="color:#1C1917;font-size:18px;font-weight:700;margin-bottom:8px;">
            Something went wrong
          </h3>
          <p style="color:#78716C;font-size:14px;margin-bottom:16px;">
            The page couldn't load. Try refreshing your browser.
          </p>
          <code style="font-size:11px;color:#A8A29E;background:#F0ECE4;
                       padding:4px 10px;border-radius:4px;">
            {escape(str(e)[:80])}
          </code>
        </div>
            """,
            unsafe_allow_html=True,
        )
