"""For Companies — B2B portal landing for employers."""

import streamlit as st

from jobeai.analytics.queries import overview_metrics
from jobeai.dashboard.theme import GROWTH, LINK, page_header, SIGNAL


def render() -> None:
    try:
        _render_content()
    except Exception as e:
        st.error(f"For Companies failed: {e}")
        import traceback

        st.code(traceback.format_exc())


def _render_content() -> None:
    page_header(
        "For Companies",
        "Reach junior tech talent with market-backed job intelligence — free for candidates, always.",
        "🏭",
    )

    try:
        m = overview_metrics()
        total = int(m.get("total_jobs", 0))
        companies = int(m.get("total_companies", 0))
    except Exception:
        total = companies = 0

    st.markdown(
        f"""
<div style="display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin-bottom:28px;">
  <div style="background:#FFFFFF;border:1px solid #E7E3DC;border-top:3px solid {SIGNAL};
      padding:20px;border-radius:8px;">
    <div style="font-size:10px;font-weight:600;letter-spacing:0.1em;text-transform:uppercase;
        color:#A8A29E;margin-bottom:8px;">Jobs indexed</div>
    <div style="font-family:'DM Mono',monospace;font-size:28px;color:#1C1917;">{total:,}</div>
  </div>
  <div style="background:#FFFFFF;border:1px solid #E7E3DC;border-top:3px solid {LINK};
      padding:20px;border-radius:8px;">
    <div style="font-size:10px;font-weight:600;letter-spacing:0.1em;text-transform:uppercase;
        color:#A8A29E;margin-bottom:8px;">Companies tracked</div>
    <div style="font-family:'DM Mono',monospace;font-size:28px;color:#1C1917;">{companies:,}</div>
  </div>
  <div style="background:#FFFFFF;border:1px solid #E7E3DC;border-top:3px solid {GROWTH};
      padding:20px;border-radius:8px;">
    <div style="font-size:10px;font-weight:600;letter-spacing:0.1em;text-transform:uppercase;
        color:#A8A29E;margin-bottom:8px;">Audience</div>
    <div style="font-family:'Outfit',sans-serif;font-size:15px;font-weight:600;color:#1C1917;
        line-height:1.4;">Junior tech · UK/EU</div>
  </div>
</div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown(
        f"""
<div style="background:#F0ECE4;border:1px solid #E7E3DC;border-radius:12px;padding:28px 32px;">
  <p style="font-family:'Playfair Display',Georgia,serif;font-size:20px;font-weight:700;
      color:#1C1917;margin:0 0 12px;">Partner with JobeAI</p>
  <p style="font-size:14px;color:#57534E;line-height:1.7;margin:0 0 20px;max-width:640px;">
    JobeAI surfaces your open roles to candidates who are actively researching the market.
    We index public job boards and ATS feeds — no paywall for job seekers.
  </p>
  <ul style="font-size:14px;color:#57534E;line-height:1.8;margin:0;padding-left:20px;">
    <li>Visibility alongside real salary and skill-demand data</li>
    <li>Junior-focused audience (0–3 years experience)</li>
    <li>UK/EU market intelligence baked into every listing</li>
  </ul>
  <p style="font-size:13px;color:#A8A29E;margin:20px 0 0;font-family:'DM Mono',monospace;">
    Contact: <span style="color:{LINK};">partners@jobeai.dev</span> · The market truth. Free. Always.
  </p>
</div>
        """,
        unsafe_allow_html=True,
    )
