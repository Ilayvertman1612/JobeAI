"""
Overview page — the "wow" first impression.

Layout:
  ABOVE THE FOLD
    • Hero: animated counter + live status bar + right-panel stats
    • Four metric cards

  BELOW THE FOLD
    1. Skill Leaderboard
    2. Role donut
    3. Hiring leaderboard
    4. Latest jobs feed
    5. Global coverage
"""

from __future__ import annotations

import streamlit as st
import plotly.graph_objects as go

from jobeai.analytics import queries
from jobeai.dashboard import theme
from jobeai.dashboard.theme import (
    AMBER, BG, BORDER, CARD, CYAN, GREEN, INDIGO, PALETTE,
    PURPLE, ROLE_COLORS, TEXT_MUTED, TEXT_PRIMARY, TEXT_SECONDARY,
    latest_jobs_html, leaderboard_html, section_header, page_header,
)

# Seniority display order and per-level colour + label
_SEN_ORDER  = ["intern", "junior", "mid", "senior", "lead", "staff", "principal"]
_SEN_COLORS = {
    "intern":    "#78716C",
    "junior":    CYAN,
    "mid":       INDIGO,
    "senior":    GREEN,
    "lead":      AMBER,
    "staff":     AMBER,
    "principal": "#6D28D9",
}

CACHE_TTL = 300


# ── Cached queries ─────────────────────────────────────────────────────────────

@st.cache_data(ttl=CACHE_TTL)
def _metrics():
    return queries.overview_metrics()

@st.cache_data(ttl=CACHE_TTL)
def _extraction_progress():
    try:
        return queries.extraction_progress()
    except Exception:
        return {"total": 0, "done": 0, "pending": 0, "failed": 0}

@st.cache_data(ttl=CACHE_TTL)
def _hero_stats():
    try:
        return queries.hero_stats()
    except Exception:
        return {}

@st.cache_data(ttl=CACHE_TTL)
def _top_skills():
    try:
        return queries.get_top_skills(15)
    except Exception:
        return __import__("pandas").DataFrame()

@st.cache_data(ttl=CACHE_TTL)
def _role_breakdown():
    try:
        return queries.get_role_breakdown()
    except Exception:
        return __import__("pandas").DataFrame()

@st.cache_data(ttl=CACHE_TTL)
def _companies():
    return queries.top_companies(10)

@st.cache_data(ttl=CACHE_TTL)
def _latest():
    try:
        return queries.latest_jobs(5)
    except Exception:
        return __import__("pandas").DataFrame()

@st.cache_data(ttl=CACHE_TTL)
def _n_skills():
    try:
        return queries.skills_count()
    except Exception:
        return 0

@st.cache_data(ttl=CACHE_TTL)
def _today_story():
    try:
        return queries.today_story()
    except Exception:
        return {}

@st.cache_data(ttl=120)
def _n_countries() -> int:
    try:
        from jobeai.db.session import get_session
        from sqlalchemy import text as _t
        with get_session() as s:
            return int(s.execute(_t(
                "SELECT COUNT(DISTINCT country) FROM companies "
                "WHERE country IS NOT NULL AND country != ''"
            )).scalar() or 0)
    except Exception:
        return 0

@st.cache_data(ttl=CACHE_TTL)
def _remote_breakdown():
    try:
        return queries.get_remote_breakdown()
    except Exception:
        return []

@st.cache_data(ttl=CACHE_TTL)
def _salary_by_seniority_ov():
    try:
        return queries.get_salary_by_seniority()
    except Exception:
        import pandas as pd
        return pd.DataFrame()


# ── Actionable insight cards ────────────────────────────────────────────────────

def _render_insight_cards(m: dict) -> None:
    """4 story-driven insight cards that lead with WHY, not WHAT."""
    import pandas as pd

    # ── Pull live data for dynamic headlines ──────────────────────────────
    sal_df = _salary_by_seniority_ov()
    j_med_k = s_med_k = 0
    if not sal_df.empty:
        j_row = sal_df[sal_df["seniority"].str.lower() == "junior"]
        s_row = sal_df[sal_df["seniority"].str.lower() == "senior"]
        j_med_k = int(float(j_row["median_sal"].iloc[0])) // 1000 if not j_row.empty else 0
        s_med_k = int(float(s_row["median_sal"].iloc[0])) // 1000 if not s_row.empty else 0

    remote_data = _remote_breakdown()
    remote_pct = remote_total = 0
    if remote_data:
        remote_total = sum(int(r.get("count", 0)) for r in remote_data)
        for r in remote_data:
            if str(r.get("remote_type", "")).lower() == "remote" and remote_total > 0:
                remote_pct = round(int(r.get("count", 0)) / remote_total * 100)

    top_skill = str(m.get("top_skill", "Python"))
    skill_pct = int(m.get("top_skill_pct", 71))
    total_jobs = int(m.get("total_jobs", 0))

    # ── Top hiring company ────────────────────────────────────────────────
    try:
        cos_df = _companies()
        top_co_name = str(cos_df.iloc[0]["name"]) if not cos_df.empty else "—"
        top_co_count = int(cos_df.iloc[0]["job_count"]) if not cos_df.empty else 0
    except Exception:
        top_co_name = "—"
        top_co_count = 0

    # ── Salary headline ──────────────────────────────────────────────────
    if j_med_k and s_med_k and j_med_k > 0:
        mult = round(s_med_k / j_med_k, 1)
        sal_headline = f"Senior earns {mult}× more than Junior"
        sal_proof = f"${j_med_k}k vs ${s_med_k}k median salary"
    else:
        sal_headline = "Seniority is the biggest salary lever"
        sal_proof = "Senior engineers earn multiples of junior pay"

    # ── Remote headline ──────────────────────────────────────────────────
    if remote_pct > 0:
        ratio = f"1 in {round(100 / remote_pct)}" if remote_pct > 0 else "1 in 4"
        rem_headline = f"{ratio} tech jobs is fully remote"
        rem_proof = f"Based on {remote_total:,} jobs with work-type data"
    else:
        rem_headline = "1 in 4 tech jobs is fully remote"
        rem_proof = "Based on jobs with work-type data"

    cards = [
        {
            "icon": "💰", "color": "#1D6B48",
            "headline": sal_headline,
            "proof": sal_proof,
            "cta": "See salary breakdown →",
            "nav": "💰  Salary Intel",
        },
        {
            "icon": "🔥", "color": "#1E40AF",
            "headline": f"{top_skill} is in {skill_pct}% of tech jobs",
            "proof": "No other skill comes close",
            "cta": "See all skills →",
            "nav": "📡  Market Intelligence",
        },
        {
            "icon": "🌍", "color": "#C8102E",
            "headline": rem_headline,
            "proof": rem_proof,
            "cta": "Browse remote jobs →",
            "nav": "🔍  Find My Jobs",
        },
        {
            "icon": "🏢", "color": "#B45309",
            "headline": f"{top_co_name} is hiring {top_co_count:,} people"
                        if top_co_count else f"{top_co_name} is hiring the most",
            "proof": "Top hiring company right now",
            "cta": "See all companies →",
            "nav": "🏢  Company Intel",
        },
    ]

    c1, c2, c3, c4 = st.columns(4, gap="small")
    for col, card in zip([c1, c2, c3, c4], cards):
        with col:
            st.markdown(f"""
<div style="
    background:#fff;
    border:1px solid #E7E3DC;
    border-top:3px solid {card['color']};
    border-radius:12px;
    padding:18px 20px;
    height:100%;
    box-shadow:0 1px 3px rgba(0,0,0,0.05);">

  <div style="font-size:20px;margin-bottom:10px;">
    {card['icon']}
  </div>

  <div style="
      font-family:'Playfair Display',Georgia,serif;
      font-size:15px;font-weight:700;
      color:#1C1917;margin-bottom:6px;
      line-height:1.3;letter-spacing:-0.2px;">
    {card['headline']}
  </div>

  <div style="
      font-family:'DM Mono',monospace;
      font-size:11px;color:#78716C;
      margin-bottom:14px;line-height:1.4;">
    {card['proof']}
  </div>

  <div style="
      font-size:12px;font-weight:600;
      color:{card['color']};cursor:pointer;">
    {card['cta']}
  </div>

</div>
            """, unsafe_allow_html=True)

            if st.button(
                card["cta"],
                key=f"story_{card['color']}",
                use_container_width=True,
                type="secondary",
            ):
                st.session_state["pending_nav"] = card["nav"]
                st.rerun()


# ── Component: Career Match CTA ──────────────────────────────────────────────

def _render_career_cta() -> None:
    """Dark gradient CTA block encouraging CV upload."""
    st.markdown("""
<div style="
    background:linear-gradient(135deg,
        #1C1917 0%, #2D1810 100%);
    border-radius:16px;
    padding:32px;
    text-align:center;
    margin:32px 0;
    position:relative;
    overflow:hidden;">

  <div style="position:absolute;top:-40px;right:-40px;
              width:200px;height:200px;
              background:rgba(200,16,46,0.06);
              border-radius:50%;"></div>

  <div style="font-family:'DM Mono',monospace;
              font-size:10px;font-weight:500;
              letter-spacing:0.2em;
              text-transform:uppercase;
              color:#C8102E;margin-bottom:14px;">
    ✦ Free · No login · 30 seconds
  </div>

  <h2 style="
      font-family:'Playfair Display',Georgia,serif;
      font-size:26px;font-weight:800;
      color:#F7F5F0;letter-spacing:-0.5px;
      margin:0 0 10px;line-height:1.2;">
    See how you fit the market
  </h2>

  <p style="font-size:14px;color:#A8A29E;
            margin:0 0 24px;max-width:420px;
            margin-left:auto;margin-right:auto;
            line-height:1.6;">
    Upload your CV and get a match score against
    real job postings in 30 seconds.
  </p>

</div>
    """, unsafe_allow_html=True)

    btn1, spacer, btn2 = st.columns([2, 1, 2])
    with btn1:
        if st.button("Upload my CV →", key="cta_upload_cv",
                      use_container_width=True, type="primary"):
            st.session_state["pending_nav"] = "🎯  My Career Match"
            st.rerun()
    with btn2:
        if st.button("Browse jobs first", key="cta_browse_jobs",
                      use_container_width=True):
            st.session_state["pending_nav"] = "🔍  Find My Jobs"
            st.rerun()


# ── Component 1 — Hero ─────────────────────────────────────────────────────────

def _render_hero(m: dict) -> None:
    total     = m.get("total_jobs",    0)
    ai_pct    = m.get("ai_pct",        0)
    salary_k  = m.get("avg_salary_k",  0)
    top_skill = m.get("top_skill",    "—")
    skill_pct = m.get("top_skill_pct", 0)
    countries = m.get("n_countries",   0)

    html = f"""
<div class="ov-hero">
  <div class="ov-bar">
    <span>JobeAI &middot; Intelligence System</span>
    <span class="ov-bar-live">Live</span>
    <span id="ov-ts">&#x2014;</span>
  </div>
  <div class="ov-body">
    <div class="ov-left">
      <div class="ov-count-label">Jobs indexed</div>
      <div class="ov-count" id="ov-n">{total:,}</div>
      <div class="ov-tagline">
        <span class="ov-tag-dot"></span>
        <span>AI-analyzed</span>
        <span class="ov-tag-sep">&middot;</span>
        <span>Updated today</span>
        <span class="ov-tag-sep">&middot;</span>
        <span>Free forever</span>
      </div>
    </div>
    <div class="ov-divider"></div>
    <div class="ov-right">
      <div class="ov-stat">
        <div class="ov-stat-lbl">Median Salary</div>
        <div class="ov-stat-val" style="color:#1D6B48;">${salary_k}k</div>
        <div class="ov-stat-hint">across all seniority levels</div>
      </div>
      <div class="ov-stat">
        <div class="ov-stat-lbl">#1 Skill in demand</div>
        <div class="ov-stat-val" style="color:#B45309;">{top_skill}</div>
        <div class="ov-stat-hint">in {skill_pct}% of all postings</div>
      </div>
      <div class="ov-stat">
        <div class="ov-stat-lbl">Global coverage</div>
        <div class="ov-stat-val" style="color:#1C1917;">{countries}</div>
        <div class="ov-stat-hint">{countries} countries &middot; {ai_pct}% AI-analyzed</div>
      </div>
    </div>
  </div>
  <div class="ov-footer">
    <div class="ov-cta">Start with Career Intelligence <span>&#8594;</span></div>
    <div class="ov-badge">&#10022; AI-Analyzed</div>
  </div>
</div>

<script>
(function(){{
  var M=['JAN','FEB','MAR','APR','MAY','JUN','JUL','AUG','SEP','OCT','NOV','DEC'];
  var d=new Date(),ts=document.getElementById('ov-ts');
  if(ts) ts.textContent=M[d.getMonth()]+' '+String(d.getDate()).padStart(2,'0')+' \u00b7 '+d.getFullYear();
  var el=document.getElementById('ov-n');
  if(!el) return;
  var T={total},DUR=1600,start=null;
  function ease(t){{return t>=1?1:1-Math.pow(2,-10*t);}}
  function tick(ts){{
    if(!start) start=ts;
    var p=Math.min((ts-start)/DUR,1);
    el.textContent=Math.round(ease(p)*T).toLocaleString('en-US');
    if(p<1) requestAnimationFrame(tick);
    else el.textContent=T.toLocaleString('en-US');
  }}
  setTimeout(function(){{requestAnimationFrame(tick);}},100);
}})();
</script>
"""
    st.markdown(html, unsafe_allow_html=True)


# ── Component 2 — Four Metric Cards ───────────────────────────────────────────

def _render_metric_cards(m: dict) -> None:
    total     = m.get("total_jobs",  0)
    extracted = m.get("extracted",   0)
    ex_pct    = m.get("ai_pct",      0)
    skills    = m.get("skills",      0)
    companies = m.get("companies",   0)

    cards = [
        {"label": "Total jobs indexed",  "color": "#1D6B48", "target": total,
         "context": "Across 7 sources \u00b7 19 countries", "id": "mc-total"},
        {"label": "AI-extracted",        "color": "#1E40AF", "target": extracted,
         "context": f"{ex_pct}% of all jobs analyzed",      "id": "mc-ext"},
        {"label": "Skills tracked",      "color": "#B45309", "target": skills,
         "context": "Mapped to real job requirements",       "id": "mc-skills"},
        {"label": "Companies hiring",    "color": "#0C7AB0", "target": companies,
         "context": "With 1+ active postings",               "id": "mc-cos"},
    ]

    cards_html = ""
    for i, c in enumerate(cards):
        delay = 0.08 + i * 0.07
        target_fmt = f"{c['target']:,}" if isinstance(c['target'], int) else str(c['target'])
        cards_html += (
            f'<div class="mc-card" style="animation-delay:{delay}s;">'
            f'<div class="mc-accent" style="background:{c["color"]};"></div>'
            f'<div class="mc-body">'
            f'<div class="mc-label">{c["label"]}</div>'
            f'<div class="mc-value" id="{c["id"]}" style="color:{c["color"]};" '
            f'data-target="{c["target"]}">{target_fmt}</div>'
            f'<div class="mc-context">{c["context"]}</div>'
            f'</div>'
            f'</div>'
        )

    html = f"""
<div class="mc-grid">{cards_html}</div>
<script>
(function(){{
  var els=document.querySelectorAll('.mc-value[data-target]');
  els.forEach(function(el,i){{
    var T=parseInt(el.getAttribute('data-target'),10);
    var DUR=1200;
    function ease(t){{return t>=1?1:1-Math.pow(2,-10*t);}}
    var start=null;
    function tick(ts){{
      if(!start) start=ts;
      var p=Math.min((ts-start)/DUR,1);
      el.textContent=Math.round(ease(p)*T).toLocaleString('en-US');
      if(p<1) requestAnimationFrame(tick);
      else el.textContent=T.toLocaleString('en-US');
    }}
    setTimeout(function(){{requestAnimationFrame(tick);}},150+i*80);
  }});
}})();
</script>
"""
    st.markdown(html, unsafe_allow_html=True)


# ── Component 3 — Skill Leaderboard ───────────────────────────────────────────

def _render_leaderboard(skills: list[tuple] | None = None) -> None:
    data = skills or [
        ("Python", 71), ("JavaScript", 58), ("AWS", 47), ("SQL", 44),
        ("React", 39), ("Docker", 35), ("TypeScript", 31), ("Kubernetes", 28),
        ("Go", 24), ("PostgreSQL", 22), ("Terraform", 19), ("Redis", 17),
        ("Java", 15), ("Rust", 13), ("GraphQL", 11),
    ]

    rows_html = ""
    for i, (name, pct) in enumerate(data[:15]):
        rank = i + 1
        if rank == 1:
            rank_color = "#C8102E"
            bar_bg     = "linear-gradient(90deg,#C8102E,#A50D26)"
            name_color = "#1C1917"
            bar_glow   = "box-shadow:0 0 8px rgba(200,16,46,0.22);"
        elif rank <= 3:
            rank_color = "#1E40AF"
            bar_bg     = "linear-gradient(90deg,#1E40AF,#1E40AF)"
            name_color = "#1C1917"
            bar_glow   = "box-shadow:0 0 6px rgba(30,64,175,0.20);"
        elif rank <= 7:
            rank_color = "#1D6B48"
            bar_bg     = "#1D6B48"
            name_color = "#57534E"
            bar_glow   = ""
        else:
            rank_color = "#A8A29E"
            bar_bg     = "#D5CFC5"
            name_color = "#78716C"
            bar_glow   = ""

        trending = (
            '<span style="font-family:\'DM Mono\',monospace;font-size:9px;'
            'font-weight:400;letter-spacing:0.1em;text-transform:uppercase;'
            'color:#C8102E;background:rgba(200,16,46,0.07);'
            'border:1px solid rgba(200,16,46,0.18);padding:1px 7px;margin-left:8px;">'
            '&#x2191; #1</span>'
        ) if rank == 1 else ""

        rows_html += (
            f'<div class="lb-row">'
            f'<span class="lb-rank" style="color:{rank_color};">{rank:02d}</span>'
            f'<span class="lb-name" style="color:{name_color};">{name}{trending}</span>'
            f'<div class="lb-track">'
            f'<div class="lb-bar" data-w="{pct}" style="background:{bar_bg};{bar_glow}width:0%;"></div>'
            f'</div>'
            f'<div class="lb-pct">'
            f'<span style="font-family:\'DM Mono\',monospace;font-size:12px;'
            f'font-weight:500;color:{rank_color};">{pct}%</span>'
            f'</div>'
            f'</div>'
        )

    html = f"""
<div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:12px;">
  <span style="font-family:'Playfair Display',Georgia,serif;font-size:15px;font-weight:700;color:#1C1917;letter-spacing:-0.01em;">Skill Leaderboard</span>
  <span style="font-family:'DM Mono',monospace;font-size:9px;color:#A8A29E;letter-spacing:0.10em;">TOP 15 &middot; BY JOB POSTINGS</span>
</div>
<div class="lb-wrap">
  <div class="lb-head">
    <span>#</span><span>Skill</span><span>Demand</span><span>Share</span>
  </div>
  {rows_html}
</div>

<script>
(function(){{
  var bars=document.querySelectorAll('.lb-bar[data-w]');
  bars.forEach(function(bar,i){{
    setTimeout(function(){{
      bar.style.width=bar.getAttribute('data-w')+'%';
    }},80+i*30);
  }});
}})();
</script>
"""
    st.markdown(html, unsafe_allow_html=True)


# ── Component 4 — Salary Range Bars ───────────────────────────────────────────

@st.cache_data(ttl=CACHE_TTL)
def _salary_by_seniority():
    try:
        return queries.get_salary_by_seniority()
    except Exception:
        return __import__("pandas").DataFrame()


def _render_salary_bars() -> None:
    """Fix 1 — financial-instrument salary range bars."""
    import pandas as pd
    sen_df = _salary_by_seniority()
    if sen_df.empty:
        return

    order_map = {s: i for i, s in enumerate(_SEN_ORDER)}
    sen_df = (
        sen_df.copy()
        .assign(_ord=lambda d: d["seniority"].str.lower().map(lambda s: order_map.get(s, 99)))
        .sort_values("_ord")
        .reset_index(drop=True)
    )

    # Compute global min/max for normalising bar widths
    all_max = float(sen_df["max_sal"].max() or 1)
    all_min = float(sen_df["min_sal"].min() or 0)
    span    = max(all_max - all_min, 1)

    rows_html = ""
    for _, row in sen_df.iterrows():
        lvl   = str(row["seniority"]).lower()
        color = _SEN_COLORS.get(lvl, INDIGO)
        lo    = float(row.get("min_sal")    or 0)
        med   = float(row.get("median_sal") or 0)
        hi    = float(row.get("max_sal")    or 0)
        if hi <= 0:
            continue

        # Normalise positions to 0-100% track width
        left_pct  = round((lo  - all_min) / span * 100, 1)
        right_pct = round((hi  - all_min) / span * 100, 1)
        dot_pct   = round((med - all_min) / span * 100, 1) if med > 0 else left_pct
        bar_width = max(right_pct - left_pct, 1)

        lo_k  = f"${int(lo)  // 1000}k" if lo  else "—"
        hi_k  = f"${int(hi)  // 1000}k" if hi  else "—"
        med_k = f"${int(med) // 1000}k" if med else "—"

        rows_html += f"""
<div class="sr-row">
  <div class="sr-level" style="color:{color};">{lvl.upper()}</div>
  <div class="sr-track">
    <div class="sr-fill" style="left:{left_pct}%;width:{bar_width}%;
         background:linear-gradient(90deg,{color}44,{color}88);"></div>
    <div class="sr-dot" style="left:{dot_pct}%;background:{color};"></div>
  </div>
  <div class="sr-range">
    <div class="sr-med" style="color:{color};">{med_k}</div>
    <div style="font-size:9px;">{lo_k}&nbsp;–&nbsp;{hi_k}</div>
  </div>
</div>"""

    if not rows_html:
        return

    st.markdown(
        f'<div class="sr-wrap">'
        f'<div class="sr-head">'
        f'<span class="sr-title">Salary by Seniority</span>'
        f'<span class="sr-sub">Median &nbsp;·&nbsp; Range</span>'
        f'</div>'
        f'{rows_html}'
        f'</div>',
        unsafe_allow_html=True,
    )


# ── Component 5 — Skill Quick-Search Chips ────────────────────────────────────

def _render_skill_chips(skills_df) -> None:
    """Fix 2 — clickable skill chips with job counts."""
    if skills_df.empty:
        return

    chips_html = ""
    for _, row in skills_df.head(12).iterrows():
        name  = str(row.get("skill", ""))
        cnt   = int(float(row.get("job_count", 0)))
        cnt_k = f"{cnt // 1000}k" if cnt >= 1000 else str(cnt)
        # chip links to the Browse page with a pre-filled query via URL
        chips_html += (
            f'<div class="sc-chip" title="Search for {name}">'
            f'<span class="sc-name">{name}</span>'
            f'<span class="sc-cnt">{cnt_k} jobs</span>'
            f'</div>'
        )

    st.markdown(
        f'<div class="sc-section">'
        f'<div class="sc-label">Top skills in demand &mdash; click to explore</div>'
        f'<div class="sc-wrap">{chips_html}</div>'
        f'</div>',
        unsafe_allow_html=True,
    )


# ── Role donut ─────────────────────────────────────────────────────────────────

def _role_donut(df, total: int) -> go.Figure:
    labels = df["role_category"].tolist()
    values = df["count"].tolist()
    colors = [
        ROLE_COLORS.get(str(l).lower(), PALETTE[i % len(PALETTE)])
        for i, l in enumerate(labels)
    ]
    fig = go.Figure(go.Pie(
        labels=labels,
        values=values,
        hole=0.62,
        marker=dict(colors=colors, line=dict(color=BG, width=2)),
        textfont=dict(color=TEXT_PRIMARY, size=11),
        hovertemplate="<b>%{label}</b><br>%{value:,} jobs (%{percent})<extra></extra>",
    ))
    fig.update_layout(
        showlegend=True,
        legend=dict(
            font=dict(color=TEXT_SECONDARY, size=11),
            bgcolor="rgba(0,0,0,0)",
            orientation="v",
            x=1.0, y=0.5,
        ),
        annotations=[dict(
            text=f"<b style='font-size:18px'>{total:,}</b><br>jobs",
            x=0.5, y=0.5,
            font=dict(size=14, color=TEXT_PRIMARY),
            showarrow=False,
            bgcolor="rgba(0,0,0,0)",
        )],
    )
    return theme.chart(fig, height=420)


def _render_salary_section() -> None:
    st.markdown(
        f'<div style="display:flex;align-items:center;justify-content:space-between;'
        f'margin:32px 0 16px;">'
        f'<div>'
        f'<div style="font-size:18px;font-weight:800;color:#1C1917;letter-spacing:-0.3px;">'
        f'Salary Intelligence</div>'
        f'<div style="font-size:12px;color:#A8A29E;margin-top:3px;">'
        f'What the market actually pays by level</div>'
        f'</div></div>',
        unsafe_allow_html=True,
    )

    df = _salary_by_seniority()
    if df.empty:
        st.info("Salary data loading…", icon="💰")
        return

    ORDER  = ["junior", "mid", "senior", "staff", "principal"]
    COLORS = {
        "junior":    "#0C7AB0",
        "mid":       "#1E40AF",
        "senior":    "#1D6B48",
        "staff":     "#B45309",
        "principal": "#C8102E",
    }
    MAX_SAL = 250_000

    bars_html = ""
    for level in ORDER:
        mask = df["seniority"].str.lower() == level
        if not mask.any():
            continue
        row   = df[mask].iloc[0]
        s_min = float(row.get("min_sal") or 0)
        s_max = float(row.get("max_sal") or 0)
        if not s_min or not s_max:
            continue
        color    = COLORS.get(level, "#1E40AF")
        left_pct = round(s_min / MAX_SAL * 100)
        bar_pct  = min(round(s_max / MAX_SAL * 100), 100)
        bars_html += (
            f'<div style="display:grid;grid-template-columns:80px 1fr 110px;'
            f'align-items:center;gap:14px;padding:10px 0;border-bottom:1px solid #F0ECE4;">'
            f'<div style="font-size:11px;font-weight:600;color:#78716C;text-transform:capitalize;">'
            f'{level}</div>'
            f'<div style="position:relative;height:6px;background:#F0ECE4;border-radius:3px;overflow:hidden;">'
            f'<div style="position:absolute;left:{left_pct}%;width:{bar_pct - left_pct}%;'
            f'height:100%;background:{color};border-radius:3px;opacity:0.85;"></div>'
            f'</div>'
            f'<div style="text-align:right;font-family:\'DM Mono\',monospace;'
            f'font-size:12px;font-weight:600;color:{color};">'
            f'${int(s_min)//1000}k\u2013${int(s_max)//1000}k</div>'
            f'</div>'
        )

    if bars_html:
        st.markdown(
            f'<div style="background:#F0ECE4;border:1px solid #E7E3DC;'
            f'border-radius:12px;padding:20px 24px;margin-bottom:28px;">'
            f'{bars_html}</div>',
            unsafe_allow_html=True,
        )


# ── Component: Quick Job Search ────────────────────────────────────────────────

def _render_quick_search(total_jobs: int) -> None:
    st.markdown(
        f'<div style="display:flex;align-items:center;justify-content:space-between;'
        f'margin:32px 0 16px;">'
        f'<div style="font-size:18px;font-weight:800;color:#1C1917;letter-spacing:-0.3px;">'
        f'Find Jobs by Skill</div>'
        f'<span style="font-size:11px;color:#A8A29E;">Search {total_jobs:,} real postings</span>'
        f'</div>',
        unsafe_allow_html=True,
    )

    # Popular skill chips (static — CSS hover, no inline JS)
    popular = [
        "Python", "JavaScript", "AWS", "React",
        "Docker", "SQL", "Go", "Kubernetes", "TypeScript",
    ]
    chips = "".join(
        f'<span style="display:inline-flex;font-family:\'DM Mono\',monospace;'
        f'font-size:11px;font-weight:500;color:#78716C;background:#F0ECE4;'
        f'border:1px solid #E7E3DC;border-radius:4px;padding:5px 12px;margin:3px;'
        f'cursor:pointer;">{skill}</span>'
        for skill in popular
    )
    st.markdown(
        f'<div style="margin-bottom:12px;">{chips}</div>',
        unsafe_allow_html=True,
    )

    search = st.text_input(
        label="quick_search",
        placeholder="🔍  Type a skill or role…",
        label_visibility="collapsed",
        key="home_search",
    )

    if search and len(search.strip()) >= 2:
        st.session_state["browse_q"] = search.strip()
        st.session_state["pending_nav"] = "🔍  Find My Jobs"
        st.rerun()


# ── Main render ────────────────────────────────────────────────────────────────

def render() -> None:
    try:
        _render_inner()
    except Exception as exc:
        st.error(f"Overview failed to load: {exc}", icon="❌")
        with st.expander("Details"):
            st.code(str(exc))


def _render_inner() -> None:
    # ── Header ─────────────────────────────────────────────────────────────────
    try:
        _total_preview = _metrics().get("total_jobs", 0)
    except Exception:
        _total_preview = 0
    page_header(
        "Market Pulse",
        f"Live intelligence from {_total_preview:,} real job postings",
        "📊",
    )

    # ── Load data ──────────────────────────────────────────────────────────────
    try:
        m = _metrics()
    except Exception:
        st.error("Cannot connect to the database. Is PostgreSQL running?", icon="❌")
        return

    ep        = _extraction_progress()
    stats     = _hero_stats()
    skills_df = _top_skills()
    n_skills  = _n_skills()

    total     = max(int(m.get("total_jobs", 0)), 1)
    extracted = int(ep.get("done", 0))
    ai_pct    = round(extracted / total * 100)
    salary_k  = int((stats.get("median_salary") or 0) / 1000)
    top_skill = str(stats.get("top_skill") or "Python")
    skill_pct = int(float(skills_df.iloc[0]["pct"])) if not skills_df.empty else 0
    companies = int(m.get("total_companies", 0))
    countries = _n_countries()

    metrics = {
        "total_jobs":    total,
        "ai_pct":        ai_pct,
        "avg_salary_k":  salary_k,
        "top_skill":     top_skill,
        "top_skill_pct": skill_pct,
        "n_countries":   countries,
        "extracted":     extracted,
        "skills":        n_skills,
        "companies":     companies,
    }

    # Section A — Hero
    _render_hero(metrics)

    # Section B — Metric cards
    _render_metric_cards(metrics)

    # Section C — Salary intelligence
    _render_salary_section()

    # Section D — Quick job search
    _render_quick_search(total)

    # Section E — Skill leaderboard
    leaderboard_data = (
        [(str(row["skill"]), int(float(row["pct"]))) for _, row in skills_df.head(15).iterrows()]
        if not skills_df.empty else None
    )
    _render_leaderboard(leaderboard_data)

    # ── Story insight cards ──────────────────────────────────────────────────
    _render_insight_cards(metrics)

    # ── Hiring leaderboard ────────────────────────────────────────────────────
    st.markdown(
        section_header(
            "Hiring Leaderboard",
            "Companies with the most active postings right now",
        ),
        unsafe_allow_html=True,
    )
    with st.spinner("Loading company data..."):
        try:
            companies_df = _companies()
        except Exception:
            import pandas as pd
            companies_df = pd.DataFrame()

    if not companies_df.empty:
        st.markdown(
            leaderboard_html(
                companies_df.to_dict("records"),
                value_key="job_count",
                name_key="name",
                unit="jobs",
            ),
            unsafe_allow_html=True,
        )
    else:
        st.info("Company data loads after the pipeline runs.", icon="ℹ️")

    st.divider()

    # ── Latest Jobs Feed ─────────────────────────────────────────────────────
    st.markdown(
        section_header("Latest Jobs", "5 most recently added postings"),
        unsafe_allow_html=True,
    )
    with st.spinner("Loading recent jobs..."):
        try:
            latest_df = _latest()
        except Exception:
            import pandas as pd
            latest_df = pd.DataFrame()

    if not latest_df.empty:
        st.markdown(latest_jobs_html(latest_df.to_dict("records")), unsafe_allow_html=True)
    else:
        st.info("No jobs collected yet.", icon="ℹ️")

    st.divider()

    # ── Global Coverage ──────────────────────────────────────────────────────
    st.markdown(
        section_header(
            "Global Coverage",
            "Job postings indexed by country — live data from 8+ sources",
        ),
        unsafe_allow_html=True,
    )
    try:
        country_df = queries.jobs_by_country(30)
    except Exception:
        import pandas as pd
        country_df = pd.DataFrame()

    if not country_df.empty:
        _COUNTRY_NAMES = {
            "US": "United States",   "GB": "United Kingdom",  "DE": "Germany",
            "FR": "France",          "CA": "Canada",          "AU": "Australia",
            "NL": "Netherlands",     "SG": "Singapore",       "IN": "India",
            "BR": "Brazil",          "PL": "Poland",          "IT": "Italy",
            "ES": "Spain",           "SE": "Sweden",          "CH": "Switzerland",
            "AT": "Austria",         "BE": "Belgium",         "MX": "Mexico",
            "NZ": "New Zealand",     "ZA": "South Africa",    "JP": "Japan",
            "KR": "South Korea",     "PT": "Portugal",        "AE": "UAE",
            "HK": "Hong Kong",       "TW": "Taiwan",          "NG": "Nigeria",
            "IL": "Israel",          "AR": "Argentina",       "CL": "Chile",
            "CO": "Colombia",        "RO": "Romania",         "CZ": "Czech Rep.",
            "HU": "Hungary",         "DK": "Denmark",         "NO": "Norway",
            "FI": "Finland",         "IE": "Ireland",         "GR": "Greece",
            "TR": "Turkey",          "UA": "Ukraine",         "PH": "Philippines",
            "MY": "Malaysia",        "TH": "Thailand",        "ID": "Indonesia",
            "VN": "Vietnam",         "PK": "Pakistan",        "EG": "Egypt",
            "MA": "Morocco",         "KE": "Kenya",           "GH": "Ghana",
            "EU": "Europe",
        }
        _FLAG_MAP = {
            "US": "🇺🇸", "GB": "🇬🇧", "DE": "🇩🇪", "FR": "🇫🇷", "CA": "🇨🇦",
            "AU": "🇦🇺", "NL": "🇳🇱", "SG": "🇸🇬", "IN": "🇮🇳", "BR": "🇧🇷",
            "PL": "🇵🇱", "IT": "🇮🇹", "ES": "🇪🇸", "SE": "🇸🇪", "CH": "🇨🇭",
            "AT": "🇦🇹", "BE": "🇧🇪", "MX": "🇲🇽", "NZ": "🇳🇿", "ZA": "🇿🇦",
            "JP": "🇯🇵", "KR": "🇰🇷", "PT": "🇵🇹", "AE": "🇦🇪", "HK": "🇭🇰",
            "TW": "🇹🇼", "NG": "🇳🇬", "IL": "🇮🇱", "AR": "🇦🇷", "CL": "🇨🇱",
            "CO": "🇨🇴", "RO": "🇷🇴", "CZ": "🇨🇿", "HU": "🇭🇺", "DK": "🇩🇰",
            "NO": "🇳🇴", "FI": "🇫🇮", "IE": "🇮🇪", "GR": "🇬🇷", "TR": "🇹🇷",
            "UA": "🇺🇦", "PH": "🇵🇭", "MY": "🇲🇾", "TH": "🇹🇭", "ID": "🇮🇩",
            "VN": "🇻🇳", "PK": "🇵🇰", "EG": "🇪🇬", "MA": "🇲🇦", "KE": "🇰🇪",
            "GH": "🇬🇭",
        }
        cards_html = ""
        for _, row in country_df.iterrows():
            code  = str(row.get("country", "")).upper()
            count = int(row.get("job_count", 0))
            flag  = _FLAG_MAP.get(code, "🌐")
            name  = _COUNTRY_NAMES.get(code, code)
            cards_html += (
                f'<div style="display:flex;align-items:center;gap:12px;'
                f'background:#FFFFFF;border:1px solid #E7E3DC;border-radius:10px;'
                f'padding:10px 16px;min-width:160px;">'
                f'<span style="font-size:26px;line-height:1;flex-shrink:0;">{flag}</span>'
                f'<div>'
                f'<div style="font-size:13px;font-weight:700;color:#1C1917;'
                f'letter-spacing:-0.01em;">{name}</div>'
                f'<div style="font-size:11px;color:#78716C;margin-top:1px;">'
                f'{count:,} jobs</div>'
                f'</div>'
                f'</div>'
            )
        st.markdown(
            f'<div style="display:flex;flex-wrap:wrap;gap:10px;margin-top:8px;">'
            f'{cards_html}</div>',
            unsafe_allow_html=True,
        )
    else:
        st.info("Global coverage data will appear after the next pipeline run.", icon="🌐")

    # ── Career Match CTA ─────────────────────────────────────────────────────
    _render_career_cta()