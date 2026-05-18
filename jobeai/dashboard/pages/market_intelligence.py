"""
Market Intelligence — Full picture of the job market.
All charts · All data · One scrollable page.
"""
import logging

import streamlit as st
import plotly.graph_objects as go

from jobeai.analytics import queries
from jobeai.dashboard.theme import (
    AMBER, GROWTH, LINK, OCEAN, SIGNAL, VIOLET, chart, page_header,
)
from jobeai.dashboard.google_charts import (
    skills_bar_chart,
    salary_range_chart,
    role_donut_chart,
    remote_bar_chart,
    companies_bar_chart,
    bubble_chart,
    timeline_area_chart,
)

logger = logging.getLogger(__name__)

# ── Color palettes ────────────────────────────────────────────────────────────

_PALETTE = [
    LINK, GROWTH, AMBER, SIGNAL, VIOLET, OCEAN,
    "#92400E", "#5B21B6", "#EA580C", "#4D7C0F",
]

_SEN_COLORS = {
    "junior":    "#0C7AB0",
    "mid":       "#1E40AF",
    "senior":    "#1D6B48",
    "staff":     "#B45309",
    "principal": "#C8102E",
    "lead":      "#6D28D9",
}

_REMOTE_COLORS = {
    "remote":  "#1D6B48",
    "hybrid":  "#B45309",
    "onsite":  "#1E40AF",
    "on-site": "#1E40AF",
}

_REMOTE_LABELS = {
    "remote":  "🌍 Remote",
    "hybrid":  "🏢 Hybrid",
    "onsite":  "📍 On-site",
    "on-site": "📍 On-site",
}


# ── Shared helpers ────────────────────────────────────────────────────────────

def _section(title: str, subtitle: str = "") -> None:
    sub_html = (
        f'<div style="font-size:12px;color:#A8A29E;margin-top:3px;">{subtitle}</div>'
        if subtitle else ""
    )
    st.markdown(
        f'<div style="margin:40px 0 16px;">'
        f'<div style="font-family:\'Playfair Display\',Georgia,serif;font-size:17px;'
        f'font-weight:800;color:#1C1917;letter-spacing:-0.3px;">{title}</div>'
        f'{sub_html}'
        f'<div style="height:1px;background:linear-gradient(90deg,#E7E3DC,'
        f'rgba(33,38,45,0));margin-top:10px;"></div>'
        f'</div>',
        unsafe_allow_html=True,
    )


def _stat_pill(label: str, value: str, color: str) -> str:
    return (
        f'<div style="background:#F0ECE4;border:1px solid #E7E3DC;'
        f'border-top:2px solid {color};border-radius:8px;padding:14px 18px;">'
        f'<div style="font-family:\'Outfit\',system-ui,sans-serif;font-size:9px;'
        f'font-weight:700;color:#A8A29E;letter-spacing:0.12em;'
        f'text-transform:uppercase;margin-bottom:6px;">{label}</div>'
        f'<div style="font-family:\'DM Mono\',monospace;font-size:22px;'
        f'font-weight:700;color:{color};letter-spacing:-0.03em;">{value}</div>'
        f'</div>'
    )


# ── Section 1 — Live stats ribbon ─────────────────────────────────────────────

def _render_ribbon(m: dict, n_skills: int) -> None:
    pills = [
        ("Total jobs",    f"{int(m.get('total_jobs', 0)):,}",       "#1E40AF"),  # deep blue
        ("AI analyzed",   f"{int(m.get('extracted', 0)):,}",        "#1D6B48"),  # forest green
        ("Skills mapped", f"{n_skills:,}",                          "#B45309"),  # amber
        ("Companies",     f"{int(m.get('total_companies', 0)):,}",  "#6D28D9"),  # violet
        ("Avg salary",    f"${m.get('avg_salary_k', 0)}k",          "#C8102E"),  # FT red
        ("Countries",     f"{m.get('n_countries', 0)}",            "#0C7AB0"),  # ocean
    ]
    cols = st.columns(6)
    for i, (label, value, color) in enumerate(pills):
        with cols[i]:
            st.markdown(_stat_pill(label, value, color), unsafe_allow_html=True)


# ── Section 2 — Top 20 skills demand ─────────────────────────────────────────

def _render_skills_chart(df, matrix_data: list | None = None, extracted: int = 0) -> None:
    """Premium Bloomberg-style horizontal bar chart with rank colours + salary chips."""
    import pandas as pd
    if not isinstance(df, pd.DataFrame) or df.empty:
        st.info("No skills data available yet.", icon="ℹ️")
        return

    df = df.head(20).copy()

    # ── Build salary lookup from the skill-salary matrix ───────────────────
    sal_map: dict[str, int] = {}
    if matrix_data:
        for r in matrix_data:
            sk = str(r.get("skill", "")).lower()
            sal = int(r.get("avg_salary") or 0)
            if sal > 0:
                sal_map[sk] = sal // 1000

    names   = df["skill"].tolist()
    counts  = df["mention_count"].tolist()
    pcts    = df["pct"].fillna(0).astype(int).tolist()
    max_cnt = max(counts) if counts else 1

    # ── Rank-based colour coding (FE palette) ───────────────────────────────
    _RANK_COLORS = []
    for i in range(len(names)):
        if i == 0:
            _RANK_COLORS.append("#C8102E")   # FT red — undisputed market leader
        elif i < 3:
            _RANK_COLORS.append("#1E40AF")   # deep blue — top tier
        elif i < 10:
            _RANK_COLORS.append("#6D28D9")   # violet — strong demand
        else:
            _RANK_COLORS.append("#78716C")   # muted ink — solid but not urgent

    # ── Y-axis labels: rank badge + skill name ──────────────────────────────
    rank_labels = [f"#{str(i + 1).zfill(2)}  {n}" for i, n in enumerate(names)]

    # ── Outside text: count + salary chip ──────────────────────────────────
    outside_texts = []
    for i, (n, cnt, pct) in enumerate(zip(names, counts, pcts)):
        sal_k = sal_map.get(n.lower(), 0)
        sal_part = f"  ·  ${sal_k}k" if sal_k else ""
        outside_texts.append(f"  {cnt:,}  ({pct}%){sal_part}")

    # ── Rich hover tooltips ─────────────────────────────────────────────────
    hover_texts = []
    for i, (n, cnt, pct) in enumerate(zip(names, counts, pcts)):
        sal_k = sal_map.get(n.lower(), 0)
        sal_line = f"<br>Avg salary: <b>${sal_k:,}k</b>" if sal_k else ""
        rank_word = (
            "🥇 Market leader" if i == 0
            else "🥈 Top tier" if i < 3
            else "⚡ Strong demand" if i < 10
            else "✓ Solid demand"
        )
        hover_texts.append(
            f"<b>{n}</b>  ·  Rank #{i + 1}<br>"
            f"Jobs requiring: <b>{cnt:,}</b><br>"
            f"Share of market: <b>{pct}%</b>"
            f"{sal_line}<br>"
            f"{rank_word}"
            f"<extra></extra>"
        )

    fig = go.Figure()

    # ── Background track (full-width grey bar) ──────────────────────────────
    fig.add_trace(go.Bar(
        x=[max_cnt * 1.18] * len(names),
        y=rank_labels,
        orientation="h",
        marker=dict(color="#F0ECE4", line=dict(width=0)),
        showlegend=False,
        hoverinfo="skip",
        width=0.55,
    ))

    # ── Data bars (rank-coloured, overlaid on track) ────────────────────────
    bar_marker = dict(color=_RANK_COLORS, line=dict(width=0), opacity=0.9)
    try:
        bar_marker["cornerradius"] = 3
    except Exception:
        pass

    fig.add_trace(go.Bar(
        x=counts,
        y=rank_labels,
        orientation="h",
        marker=bar_marker,
        text=outside_texts,
        textposition="outside",
        textfont=dict(color="#78716C", size=11, family="DM Mono, monospace"),
        hovertemplate=hover_texts,
        showlegend=False,
        width=0.55,
        cliponaxis=False,
    ))

    # ── Insight annotation ──────────────────────────────────────────────────
    top_name  = names[0] if names else "Python"
    top_pct   = pcts[0]  if pcts  else 0
    next_pct  = pcts[1]  if len(pcts) > 1 else 0
    gap_pp    = max(0, top_pct - next_pct)
    if gap_pp > 0:
        insight = (
            f"💡 {top_name} leads by {gap_pp} percentage points over the next skill"
        )
    else:
        insight = f"💡 {top_name} appears in {top_pct}% of AI-analyzed postings"

    fig.add_annotation(
        text=insight,
        xref="paper", yref="paper",
        x=0, y=1.055,
        showarrow=False,
        font=dict(size=12, color="#B45309", family="Outfit, sans-serif"),
        xanchor="left",
        yanchor="bottom",
        bgcolor="rgba(245,158,11,0.07)",
        borderpad=7,
    )

    fig.update_layout(
        barmode="overlay",
        yaxis=dict(
            autorange="reversed",
            tickfont=dict(
                size=12, color="#78716C",
                family="DM Mono, monospace",
            ),
        ),
        xaxis=dict(
            showgrid=False,
            showticklabels=False,
            range=[0, max_cnt * 1.55],   # room for outside text
        ),
        bargap=0.3,
    )

    subtitle_base = (
        f"Based on {extracted:,} AI-analyzed job postings" if extracted
        else "Based on AI-analyzed job postings"
    )
    fig = chart(
        fig,
        title="Top 20 Skills by Market Demand",
        height=640,
        subtitle=(
            f"{subtitle_base}  ·  🔴 Leader · 🔵 Top tier · 🟣 Strong · ⬛ Solid"
        ),
        source=f"JobeAI · {len(names)} skills ranked by mention frequency across all AI-analyzed postings",
    )
    st.plotly_chart(fig, use_container_width=True)


# ── Section 3 — Salary by seniority range bars ───────────────────────────────

def _render_salary_chart(df) -> None:
    """Callout cards with count-up animation + premium range bars."""
    import pandas as pd
    if not isinstance(df, pd.DataFrame) or df.empty:
        st.info("No salary data available yet.", icon="ℹ️")
        return

    ORDER = ["junior", "mid", "senior", "staff", "principal", "lead"]
    order_map = {s: i for i, s in enumerate(ORDER)}
    df = df.copy()
    df["_ord"] = df["seniority"].str.lower().map(lambda s: order_map.get(s, 99))
    df = df[df["seniority"].str.lower().isin(ORDER)].sort_values("_ord")
    if df.empty:
        st.info("No salary data with recognized seniority levels.", icon="ℹ️")
        return

    # ── Callout numbers ─────────────────────────────────────────────────────
    j_row = df[df["seniority"].str.lower() == "junior"]
    s_row = df[df["seniority"].str.lower() == "senior"]
    j_med_k = int(float(j_row["median_sal"].iloc[0])) // 1000 if not j_row.empty else 0
    s_med_k = int(float(s_row["median_sal"].iloc[0])) // 1000 if not s_row.empty else 0
    premium  = round((s_med_k / j_med_k - 1) * 100) if j_med_k > 0 else 0
    multiplier = round(s_med_k / j_med_k, 1) if j_med_k > 0 else 0

    # Currency mix: sum UK and US counts across all seniority rows
    total_uk = int(df["uk_count"].sum()) if "uk_count" in df.columns else 0
    total_us = int(df["us_count"].sum()) if "us_count" in df.columns else 0
    total_sal_jobs = int(df["job_count"].sum()) if "job_count" in df.columns else 0
    currency_note = ""
    if total_uk > 0 and total_us > 0:
        currency_note = (
            f" · mix of GBP ({total_uk:,} UK) and USD ({total_us:,} US) roles"
        )
    elif total_uk > 0:
        currency_note = f" · primarily GBP ({total_uk:,} UK roles)"
    elif total_us > 0:
        currency_note = f" · primarily USD ({total_us:,} US roles)"

    insight_txt = (
        f"💡 Senior engineers earn {multiplier}× more than junior"
        " — the fastest ROI in tech is levelling up"
        if j_med_k and s_med_k else
        "💡 Salary data is based on jobs with disclosed compensation"
    )

    # 3 callout pills — Junior median · Senior median · Gap multiplier
    st.markdown(
        f"""
        <div style="display:flex;gap:12px;margin-bottom:20px;flex-wrap:wrap;">
          <div style="flex:1;min-width:140px;background:#F0ECE4;border:1px solid #E7E3DC;
                      border-top:2px solid #1E40AF;border-radius:8px;padding:14px 18px;">
            <div style="font-family:'Outfit',sans-serif;font-size:9px;font-weight:700;color:#A8A29E;
                        letter-spacing:.12em;text-transform:uppercase;margin-bottom:6px;">Junior median</div>
            <div style="font-family:'DM Mono',monospace;font-size:22px;
                        font-weight:700;color:#1E40AF;letter-spacing:-0.03em;">${j_med_k}k</div>
          </div>
          <div style="flex:1;min-width:140px;background:#F0ECE4;border:1px solid #E7E3DC;
                      border-top:2px solid #1D6B48;border-radius:8px;padding:14px 18px;">
            <div style="font-family:'Outfit',sans-serif;font-size:9px;font-weight:700;color:#A8A29E;
                        letter-spacing:.12em;text-transform:uppercase;margin-bottom:6px;">Senior median</div>
            <div style="font-family:'DM Mono',monospace;font-size:22px;
                        font-weight:700;color:#1D6B48;letter-spacing:-0.03em;">${s_med_k}k</div>
          </div>
          <div style="flex:1;min-width:140px;background:rgba(200,16,46,.06);
                      border:1px solid rgba(200,16,46,.25);border-top:2px solid #C8102E;
                      border-radius:8px;padding:14px 18px;">
            <div style="font-family:'Outfit',sans-serif;font-size:9px;font-weight:700;color:#C8102E;
                        letter-spacing:.12em;text-transform:uppercase;margin-bottom:6px;">Gap</div>
            <div style="font-family:'DM Mono',monospace;font-size:22px;
                        font-weight:700;color:#C8102E;letter-spacing:-0.03em;">{multiplier}×</div>
          </div>
          <div style="flex:2;min-width:220px;background:rgba(245,158,11,.05);
                      border:1px solid rgba(245,158,11,.18);border-radius:8px;
                      padding:14px 16px;display:flex;align-items:center;">
            <div style="font-family:'Outfit',sans-serif;font-size:13px;color:#B45309;line-height:1.5;">{insight_txt}</div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # ── Range bars ──────────────────────────────────────────────────────────
    fig = go.Figure()
    j_med_full = float(j_row["median_sal"].iloc[0]) if not j_row.empty else 0

    for _, row in df.iterrows():
        lvl   = str(row["seniority"]).lower()
        label = lvl.capitalize()
        color = _SEN_COLORS.get(lvl, "#1E40AF")
        s_min = float(row.get("min_sal") or 0)
        s_max = float(row.get("max_sal") or 0)
        s_med = float(row.get("median_sal") or 0)
        if s_max <= 0:
            continue

        # Translucent range fill
        fig.add_trace(go.Bar(
            name=label,
            x=[s_max - s_min],
            y=[label],
            base=[s_min],
            orientation="h",
            marker=dict(color=color, opacity=0.20, line=dict(width=0)),
            showlegend=False,
            hovertemplate=(
                f"<b>{label}</b><br>"
                f"Range: ${int(s_min)//1000}k – ${int(s_max)//1000}k<br>"
                f"Median: ${int(s_med)//1000}k"
                f"<extra></extra>"
            ),
            width=0.5,
        ))

        # Median as vertical line-ns marker
        if s_med > 0:
            mult_lbl = ""
            if j_med_full > 0 and lvl != "junior" and s_med > j_med_full:
                mult_lbl = f"  {round(s_med/j_med_full,1)}× jr"
            fig.add_trace(go.Scatter(
                x=[s_med],
                y=[label],
                mode="markers+text",
                marker=dict(
                    color=color, size=18, symbol="line-ns",
                    line=dict(color=color, width=3),
                ),
                text=[f"${int(s_med)//1000}k{mult_lbl}"],
                textposition="top center",
                textfont=dict(color=color, size=11, family="DM Mono"),
                showlegend=False,
                hoverinfo="skip",
            ))

        # Min/max end-cap labels
        fig.add_annotation(
            x=s_min, y=label, text=f"${int(s_min)//1000}k",
            showarrow=False, xanchor="right", xshift=-5,
            font=dict(size=9, color="#A8A29E", family="DM Mono"),
        )
        fig.add_annotation(
            x=s_max, y=label, text=f"${int(s_max)//1000}k",
            showarrow=False, xanchor="left", xshift=5,
            font=dict(size=9, color="#A8A29E", family="DM Mono"),
        )

    fig.update_layout(
        barmode="overlay",
        yaxis=dict(
            autorange="reversed",
            tickfont=dict(size=13, color="#1C1917", family="Outfit"),
        ),
        xaxis=dict(
            tickvals=[40000, 60000, 80000, 100000, 120000, 150000, 180000, 220000],
            ticktext=["$40k", "$60k", "$80k", "$100k", "$120k", "$150k", "$180k", "$220k"],
            tickfont=dict(size=10, color="#A8A29E", family="DM Mono"),
            gridcolor="rgba(255,255,255,0.04)",
        ),
    )
    fig = chart(
        fig,
        title="Salary Ranges by Seniority Level",
        height=340,
        subtitle=f"Outliers filtered · USD and GBP included · {total_sal_jobs:,} jobs with disclosed salary",
        source="JobeAI · USD+GBP · outliers removed ($5k–$400k band)",
    )
    st.plotly_chart(fig, use_container_width=True)


# ── Section 4 — Role breakdown donut ─────────────────────────────────────────

_ROLE_COLORS = {
    "software engineering": "#1E40AF",  # deep blue
    "software engineer":    "#1E40AF",
    "data":                 "#1D6B48",  # forest green
    "data / analytics":     "#1D6B48",
    "analytics":            "#1D6B48",
    "devops":               "#B45309",  # amber
    "ai":                   "#6D28D9",  # violet
    "ai / ml":              "#6D28D9",
    "machine learning":     "#6D28D9",
    "product":              "#0C7AB0",  # ocean
    "design":               "#C8102E",  # FT red
    "security":             "#C8102E",
    "other":                "#78716C",  # muted ink
}

def _render_role_donut(df, total_jobs: int = 0) -> None:
    """Two-column: compact donut (left) + ranked HTML list (right)."""
    import pandas as pd
    if not isinstance(df, pd.DataFrame) or df.empty:
        st.info("No role data available yet.", icon="ℹ️")
        return

    raw_labels = [str(r).replace("_", " ").title() for r in df["role_category"].tolist()]
    values     = [int(v) for v in df["count"].tolist()]
    total      = sum(values)
    colors     = [
        _ROLE_COLORS.get(lbl.lower(), _PALETTE[i % len(_PALETTE)])
        for i, lbl in enumerate(raw_labels)
    ]

    # Top role for insight
    top_label = raw_labels[0] if raw_labels else "Software Engineering"
    top_pct   = round(values[0] / total * 100) if total > 0 else 0

    col_donut, col_list = st.columns([1, 1], gap="large")

    with col_donut:
        # Pull out the largest slice so it gets a bolder label
        pulls  = [0.04 if i == 0 else 0 for i in range(len(raw_labels))]
        # Show label only on the largest slice (bold via <b>)
        slice_text = [
            f"<b>{lbl}</b><br>{round(v/total*100) if total else 0}%"
            if i == 0 else ""
            for i, (lbl, v) in enumerate(zip(raw_labels, values))
        ]

        fig = go.Figure(go.Pie(
            labels=raw_labels,
            values=values,
            hole=0.68,
            marker=dict(colors=colors, line=dict(color="#F7F5F0", width=2)),
            text=slice_text,
            textinfo="text",
            textfont=dict(size=13, color="#1C1917", family="Outfit, sans-serif"),
            pull=pulls,
            hovertemplate="<b>%{label}</b><br>%{value:,} jobs · %{percent:.1%}<extra></extra>",
            sort=False,
        ))
        fig.add_annotation(
            text=f"<b>{total:,}</b><br><span style='font-size:11px'>total jobs</span>",
            x=0.5, y=0.5,
            font=dict(size=18, color="#1C1917", family="DM Mono, monospace"),
            showarrow=False,
            align="center",
        )
        fig.add_annotation(
            text=f"💡 {top_label} leads with {top_pct}% of all tech jobs",
            xref="paper", yref="paper",
            x=0, y=1.06, showarrow=False,
            font=dict(size=11, color="#B45309", family="Outfit, sans-serif"),
            xanchor="left",
            bgcolor="rgba(245,158,11,0.07)",
            borderpad=5,
        )
        total_sub = f"{total:,} classified jobs"
        if total_jobs and total_jobs > total:
            total_sub += f" · {round(total/total_jobs*100)}% of {total_jobs:,} total"
        fig = chart(fig, title="Jobs by Role Category", height=340,
                    subtitle=total_sub)
        st.plotly_chart(fig, use_container_width=True)

    with col_list:
        rows_html = ""
        for i, (lbl, cnt, color) in enumerate(zip(raw_labels, values, colors)):
            pct = round(cnt / total * 100) if total > 0 else 0
            is_top = i == 0
            bar_w  = max(4, pct)
            bg     = "background:rgba(30,64,175,0.04);border-left:2px solid #1E40AF;" if is_top else ""
            rows_html += (
                f'<div style="display:flex;align-items:center;gap:10px;'
                f'padding:9px 10px;border-radius:6px;margin-bottom:4px;{bg}">'
                f'<div style="width:10px;height:10px;border-radius:50%;'
                f'background:{color};flex-shrink:0;"></div>'
                f'<div style="flex:1;min-width:0;">'
                f'<div style="font-size:13px;color:{"#1C1917" if is_top else "#78716C"};'
                f'font-weight:{"600" if is_top else "400"};'
                f'white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">{lbl}</div>'
                f'<div style="margin-top:4px;height:3px;background:#F0ECE4;border-radius:2px;">'
                f'<div style="width:{bar_w}%;height:3px;background:{color};border-radius:2px;"></div>'
                f'</div></div>'
                f'<div style="text-align:right;flex-shrink:0;">'
                f'<div style="font-family:\'DM Mono\',monospace;font-size:12px;'
                f'color:#1C1917;font-weight:600;">{cnt:,}</div>'
                f'<div style="font-size:10px;color:#A8A29E;">{pct}%</div>'
                f'</div></div>'
            )
        st.markdown(
            f'<div style="padding:16px 0;margin-top:36px;">'
            f'<div style="font-size:10px;font-weight:700;color:#A8A29E;'
            f'letter-spacing:.12em;text-transform:uppercase;margin-bottom:12px;">'
            f'Role breakdown — ranked</div>'
            f'{rows_html}</div>',
            unsafe_allow_html=True,
        )


# ── Section 5 — Remote / Hybrid / On-site progress bars ──────────────────────

def _render_remote_donut(data: list, total_jobs: int = 0) -> None:
    """Honest horizontal bars — always labelled with data coverage."""
    if not data:
        st.info("No remote type data available yet.", icon="ℹ️")
        return

    _ORDER = ["remote", "hybrid", "onsite", "on-site"]
    _ICONS = {"remote": "🌍", "hybrid": "🏢", "onsite": "📍", "on-site": "📍"}

    rows, total = [], 0
    for r in data:
        rt = str(r.get("remote_type") or "").lower()
        cnt = int(r.get("count", 0))
        if rt in _REMOTE_LABELS:
            rows.append((rt, cnt))
            total += cnt

    if not rows:
        st.info("No labeled remote type data yet.", icon="ℹ️")
        return

    # Sort by defined order
    rows.sort(key=lambda x: _ORDER.index(x[0]) if x[0] in _ORDER else 99)

    # Insight: which type dominates
    top_rt, top_cnt = rows[0]
    top_pct = round(top_cnt / total * 100) if total > 0 else 0
    top_lbl = _REMOTE_LABELS.get(top_rt, top_rt.title()).replace("🌍 ", "").replace("🏢 ", "").replace("📍 ", "")

    bars_html = ""
    for rt, cnt in rows:
        pct   = round(cnt / total * 100) if total > 0 else 0
        color = _REMOTE_COLORS.get(rt, "#A8A29E")
        icon  = _ICONS.get(rt, "")
        lbl   = _REMOTE_LABELS.get(rt, rt.title())
        bars_html += (
            f'<div style="display:flex;align-items:center;gap:12px;margin-bottom:14px;">'
            f'<div style="width:110px;font-size:13px;color:#78716C;flex-shrink:0;">{icon} {lbl.split(" ", 1)[-1]}</div>'
            f'<div style="flex:1;background:#F0ECE4;border-radius:4px;height:10px;">'
            f'<div style="width:{pct}%;height:10px;background:{color};border-radius:4px;'
            f'transition:width 1s ease;"></div></div>'
            f'<div style="width:40px;text-align:right;font-family:\'DM Mono\',monospace;'
            f'font-size:14px;font-weight:700;color:#1C1917;flex-shrink:0;">{pct}%</div>'
            f'<div style="width:72px;text-align:right;font-family:\'DM Mono\',monospace;'
            f'font-size:11px;color:#A8A29E;flex-shrink:0;">{cnt:,} jobs</div>'
            f'</div>'
        )

    _total_jobs = int(total_jobs) if total_jobs else total
    _coverage_pct = round(total / _total_jobs * 100) if _total_jobs > 0 else 0
    _missing_pct  = max(0, 100 - _coverage_pct)

    st.markdown(
        f'<div style="padding:18px 20px;background:#F0ECE4;border:1px solid #E7E3DC;'
        f'border-radius:10px;margin-top:8px;">'
        f'<div style="font-family:\'Playfair Display\',Georgia,serif;font-size:15px;font-weight:800;'
        f'color:#1C1917;margin-bottom:4px;">Work Type Distribution</div>'
        f'<div style="font-family:\'Outfit\',sans-serif;font-size:11px;color:#A8A29E;margin-bottom:10px;">'
        f'Based on {total:,} of {_total_jobs:,} jobs with work-type data '
        f'({_coverage_pct}% coverage)</div>'
        # Warning banner: most of the dataset lacks this field
        f'<div style="font-family:\'Outfit\',sans-serif;font-size:12px;color:#C8102E;margin-bottom:16px;'
        f'background:rgba(200,16,46,.06);border:1px solid rgba(200,16,46,.22);'
        f'padding:8px 12px;border-radius:6px;">'
        f'⚠️ {_missing_pct}% of jobs have no work-type recorded — bars below only reflect the {_coverage_pct}% with data.'
        f'</div>'
        f'<div style="font-family:\'Outfit\',sans-serif;font-size:12px;color:#B45309;margin-bottom:16px;'
        f'background:rgba(245,158,11,.07);padding:6px 10px;border-radius:5px;">'
        f'💡 Among jobs with known work type, {top_lbl} leads at {top_pct}%'
        f'</div>'
        f'{bars_html}'
        f'<div style="font-size:9px;color:#A8A29E;margin-top:14px;'
        f'font-family:\'DM Mono\',monospace;letter-spacing:.08em;">'
        f'Source: JobeAI · {total:,} of {_total_jobs:,} jobs tagged with work type</div>'
        f'</div>',
        unsafe_allow_html=True,
    )


# ── Section 6 — Top hiring companies ─────────────────────────────────────────

_COMPANY_PALETTE = [
    "#1E40AF", "#1D6B48", "#B45309", "#6D28D9", "#0C7AB0",
    "#ec4899", "#C8102E", "#4D7C0F", "#f97316", "#14b8a6",
    "#6D28D9", "#EA580C", "#3b82f6", "#e11d48", "#0ea5e9",
]

def _render_companies_chart(data: list) -> None:
    """Premium HTML company list: initials circle + indigo bar + salary chip."""
    if not data:
        st.info("No company data available yet.", icon="ℹ️")
        return

    max_cnt = max((int(c.get("job_count", 0)) for c in data), default=1)
    top_name = str(data[0].get("name", "")) if data else ""
    top_cnt  = int(data[0].get("job_count", 0)) if data else 0
    second   = int(data[1].get("job_count", 0)) if len(data) > 1 else 0
    ratio    = round(top_cnt / second, 1) if second > 0 else 0
    insight  = (
        f"💡 {top_name} posts {ratio}× more jobs than the next company"
        if ratio >= 1.5 else
        f"💡 {top_name} leads tech hiring with {top_cnt:,} open roles"
    )

    rows_html = ""
    for i, c in enumerate(data):
        name    = str(c.get("name", ""))
        cnt     = int(c.get("job_count", 0))
        sal_k   = int(c.get("avg_salary") or 0) // 1000
        initial = name[0].upper() if name else "?"
        color   = _COMPANY_PALETTE[i % len(_COMPANY_PALETTE)]
        bar_w   = max(2, round(cnt / max_cnt * 100))
        is_top1 = i == 0
        is_top3 = i < 3

        # Salary tier badge (FE palette per spec)
        if sal_k >= 150:
            chip_color, chip_bg, chip_border = "#1D6B48", "rgba(29,107,72,.12)",   "rgba(29,107,72,.30)"
        elif sal_k >= 100:
            chip_color, chip_bg, chip_border = "#1E40AF", "rgba(30,64,175,.10)",   "rgba(30,64,175,.28)"
        elif sal_k > 0:
            chip_color, chip_bg, chip_border = "#B45309", "rgba(180,83,9,.10)",    "rgba(180,83,9,.28)"
        else:
            chip_color, chip_bg, chip_border = "", "", ""

        sal_chip = (
            f'<div style="font-family:\'DM Mono\',monospace;font-size:11px;'
            f'font-weight:700;color:{chip_color};background:{chip_bg};'
            f'border:1px solid {chip_border};'
            f'padding:2px 8px;border-radius:4px;flex-shrink:0;">${sal_k}k</div>'
            if sal_k > 0 else ""
        )

        # Highlight: #1 gets red-left accent + bold name; #2-3 get blue accent
        if is_top1:
            highlight   = "background:rgba(200,16,46,0.04);border-left:3px solid #C8102E;"
            name_weight = "700"
            name_color  = "#1C1917"
            bar_color   = "#C8102E"
            bar_opacity = "1"
            rank_badge  = (
                '<span style="font-family:\'DM Mono\',monospace;font-size:9px;font-weight:700;'
                'color:#C8102E;background:rgba(200,16,46,.1);padding:1px 5px;border-radius:3px;'
                'margin-left:6px;letter-spacing:.08em;">#1</span>'
            )
        elif is_top3:
            highlight   = "background:rgba(30,64,175,0.03);border-left:2px solid #1E40AF;"
            name_weight = "600"
            name_color  = "#1C1917"
            bar_color   = "#1E40AF"
            bar_opacity = "0.9"
            rank_badge  = ""
        else:
            highlight   = ""
            name_weight = "400"
            name_color  = "#78716C"
            bar_color   = "#1E40AF"
            bar_opacity = "0.5"
            rank_badge  = ""

        rows_html += (
            f'<div style="display:flex;align-items:center;gap:10px;padding:8px 10px;'
            f'border-radius:6px;margin-bottom:3px;{highlight}">'
            f'<div style="width:28px;height:28px;border-radius:50%;background:{color};'
            f'display:flex;align-items:center;justify-content:center;'
            f'font-size:12px;font-weight:700;color:#F7F5F0;flex-shrink:0;">{initial}</div>'
            f'<div style="flex:1;min-width:0;">'
            f'<div style="font-family:\'Outfit\',sans-serif;font-size:13px;color:{name_color};'
            f'font-weight:{name_weight};'
            f'white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">{name}{rank_badge}</div>'
            f'<div style="margin-top:4px;height:4px;background:#F0ECE4;border-radius:2px;">'
            f'<div style="width:{bar_w}%;height:4px;background:{bar_color};border-radius:2px;'
            f'opacity:{bar_opacity};"></div>'
            f'</div></div>'
            f'<div style="font-family:\'DM Mono\',monospace;font-size:13px;'
            f'font-weight:600;color:#1C1917;flex-shrink:0;">{cnt:,}</div>'
            # Salary chip
            f'{sal_chip}'
            f'</div>'
        )

    st.markdown(
        f'<div style="background:#F0ECE4;border:1px solid #E7E3DC;border-radius:10px;'
        f'padding:20px;">'
        f'<div style="font-family:\'Playfair Display\',sans-serif;font-size:15px;font-weight:800;'
        f'color:#1C1917;margin-bottom:4px;">Top Hiring Companies</div>'
        f'<div style="font-family:\'Outfit\',sans-serif;font-size:11px;color:#A8A29E;margin-bottom:4px;">'
        f'Bar = open roles  ·  chip = avg salary  ·  '
        f'<span style="color:#1D6B48;font-weight:600;">≥$150k</span> · '
        f'<span style="color:#1E40AF;font-weight:600;">$100–150k</span> · '
        f'<span style="color:#B45309;font-weight:600;">&lt;$100k</span></div>'
        f'<div style="font-size:12px;color:#B45309;margin-bottom:16px;'
        f'background:rgba(245,158,11,.07);padding:6px 10px;border-radius:5px;">'
        f'{insight}</div>'
        f'{rows_html}'
        f'<div style="font-size:9px;color:#A8A29E;margin-top:12px;'
        f'font-family:\'DM Mono\',monospace;letter-spacing:.08em;">'
        f'Source: JobeAI · top {len(data)} companies by open role count</div>'
        f'</div>',
        unsafe_allow_html=True,
    )


# ── Section 7 — Skill demand vs salary bubble (with quadrants) ────────────────

def _render_bubble_chart(data: list) -> None:
    """4-quadrant bubble chart: INVEST NOW / PREMIUM RARE / GATEWAY / LOW PRIORITY."""
    if not data:
        st.info("No skill/salary data yet — requires AI extraction.", icon="ℹ️")
        return

    import statistics
    skills     = [str(r.get("skill", ""))       for r in data]
    job_counts = [int(r.get("job_count", 0))    for r in data]
    avg_sals   = [int(r.get("avg_salary") or 0) for r in data]

    # Filter out zeros
    valid = [(s, j, a) for s, j, a in zip(skills, job_counts, avg_sals) if j > 0 and a > 0]
    if not valid:
        st.info("No skill/salary data with valid values.", icon="ℹ️")
        return
    skills, job_counts, avg_sals = zip(*valid)

    med_cnt = statistics.median(job_counts)
    med_sal = statistics.median(avg_sals)

    # Assign quadrant (FE palette, spec labels)
    def _quadrant(jc: int, sal: int):
        hi_sal = sal >= med_sal
        hi_dem = jc  >= med_cnt
        if hi_sal and hi_dem:
            return "INVEST NOW",     "#1D6B48", "High demand + high pay — learn this now"
        if hi_sal and not hi_dem:
            return "PREMIUM NICHE",  "#B45309", "High salary, lower supply of roles"
        if not hi_sal and hi_dem:
            return "ENTRY SKILLS",   "#1E40AF", "High demand — good entry point"
        return     "LOW PRIORITY",   "#78716C", "Low salary + low demand"

    quadrants, bubble_colors, verdicts = [], [], []
    for jc, sal in zip(job_counts, avg_sals):
        q, c, v = _quadrant(jc, sal)
        quadrants.append(q)
        bubble_colors.append(c)
        verdicts.append(v)

    # Bubble sizes
    max_jc = max(job_counts)
    sizes  = [max(10, min(44, int(jc / max_jc * 44))) for jc in job_counts]

    # Show labels only for top 10 by job count
    top10_idx = sorted(range(len(job_counts)), key=lambda i: job_counts[i], reverse=True)[:10]
    text_labels = [
        skills[i] if i in top10_idx else ""
        for i in range(len(skills))
    ]

    hover_texts = [
        f"<b>{skills[i]}</b><br>"
        f"Jobs: <b>{job_counts[i]:,}</b><br>"
        f"Avg salary: <b>${avg_sals[i]//1000}k</b><br>"
        f"Quadrant: <b>{quadrants[i]}</b><br>"
        f"{verdicts[i]}<extra></extra>"
        for i in range(len(skills))
    ]

    fig = go.Figure(go.Scatter(
        x=list(job_counts),
        y=list(avg_sals),
        mode="markers+text",
        marker=dict(
            size=sizes,
            color=bubble_colors,
            opacity=0.82,
            line=dict(color="#F7F5F0", width=1.5),
        ),
        text=text_labels,
        textposition="top center",
        textfont=dict(size=10, color="#1C1917", family="Outfit"),
        hovertemplate=hover_texts,
    ))

    # ── Quadrant divider lines ──────────────────────────────────────────────
    x_rng = [min(job_counts) * 0.7, max(job_counts) * 1.2]
    y_rng = [min(avg_sals)  * 0.85, max(avg_sals)  * 1.15]

    fig.add_shape(type="line",
        x0=med_cnt, x1=med_cnt, y0=y_rng[0], y1=y_rng[1],
        line=dict(color="#E7E3DC", width=1, dash="dash"),
    )
    fig.add_shape(type="line",
        x0=x_rng[0], x1=x_rng[1], y0=med_sal, y1=med_sal,
        line=dict(color="#E7E3DC", width=1, dash="dash"),
    )

    # ── Quadrant labels ─────────────────────────────────────────────────────
    _ql_common = dict(size=11, family="Outfit, sans-serif")
    fig.add_annotation(text="↗ INVEST NOW",      x=x_rng[1], y=y_rng[1],
        xanchor="right", yanchor="top",    showarrow=False,
        font=dict(color="#1D6B48", **_ql_common),
        bgcolor="rgba(29,107,72,.10)",  borderpad=5)
    fig.add_annotation(text="↖ PREMIUM NICHE",   x=x_rng[0], y=y_rng[1],
        xanchor="left",  yanchor="top",    showarrow=False,
        font=dict(color="#B45309", **_ql_common),
        bgcolor="rgba(180,83,9,.10)",   borderpad=5)
    fig.add_annotation(text="↘ ENTRY SKILLS",    x=x_rng[1], y=y_rng[0],
        xanchor="right", yanchor="bottom", showarrow=False,
        font=dict(color="#1E40AF", **_ql_common),
        bgcolor="rgba(30,64,175,.10)",  borderpad=5)
    fig.add_annotation(text="↙ LOW PRIORITY",    x=x_rng[0], y=y_rng[0],
        xanchor="left",  yanchor="bottom", showarrow=False,
        font=dict(color="#78716C", **_ql_common),
        bgcolor="rgba(120,113,108,.10)", borderpad=5)

    # Insight: find top INVEST NOW skill
    invest_skills = [
        skills[i] for i in range(len(skills)) if quadrants[i] == "INVEST NOW"
    ]
    if len(invest_skills) >= 2:
        insight_txt = f"💡 {invest_skills[0]} + {invest_skills[1]} sit in INVEST NOW — high pay, high demand"
    elif invest_skills:
        insight_txt = f"💡 {invest_skills[0]} leads the INVEST NOW quadrant"
    else:
        insight_txt = "💡 Top-right quadrant = highest salary + highest demand"

    fig.add_annotation(
        text=insight_txt,
        xref="paper", yref="paper",
        x=0, y=1.055, showarrow=False,
        font=dict(size=12, color="#B45309", family="Outfit"),
        xanchor="left",
        bgcolor="rgba(245,158,11,0.07)", borderpad=6,
    )

    fig.update_layout(
        xaxis=dict(
            title="Job postings", range=x_rng,
            tickformat=",", gridcolor="rgba(0,0,0,0.04)",
            tickfont=dict(size=10, color="#A8A29E", family="DM Mono"),
        ),
        yaxis=dict(
            title="Avg salary (USD)", range=y_rng,
            tickformat="$,.0f", gridcolor="rgba(0,0,0,0.04)",
            tickfont=dict(size=10, color="#A8A29E", family="DM Mono"),
        ),
    )
    fig = chart(
        fig,
        title="Skill Value Matrix — Demand vs Salary",
        height=520,
        subtitle=(
            "🟢 INVEST NOW · 🟡 PREMIUM NICHE · 🔵 ENTRY SKILLS · ⬛ LOW PRIORITY  "
            "· bubble size = job count · labels on top 10"
        ),
        source="JobeAI · skills with salary data · quadrant dividers = median demand & median salary",
    )
    st.plotly_chart(fig, use_container_width=True)


# ── Section 8 — Jobs collected over time ──────────────────────────────────────

def _render_timeline_chart(data: list, total_jobs: int = 0) -> None:
    """Gradient area chart with spline, today marker, milestone dots, below metrics."""
    if not data:
        st.info("Timeline data not available yet — pipeline needs to run.", icon="ℹ️")
        return

    import pandas as pd
    from datetime import datetime, timezone
    df = pd.DataFrame(data)
    if df.empty or "day" not in df.columns:
        st.info("Not enough data for timeline yet.", icon="ℹ️")
        return

    df["day"] = pd.to_datetime(df["day"])
    df = df.sort_values("day").reset_index(drop=True)
    df["cumulative"] = df["count"].cumsum()

    today_dt  = datetime.now(tz=timezone.utc).date()
    total_now = int(df["cumulative"].iloc[-1]) if not df.empty else 0
    today_cnt = int(df[df["day"].dt.date == today_dt]["count"].sum()) if not df.empty else 0
    n_days    = (df["day"].iloc[-1] - df["day"].iloc[0]).days + 1 if len(df) > 1 else 1
    avg_7d    = int(df["count"].tail(7).mean()) if len(df) >= 7 else int(df["count"].mean())

    fig = go.Figure()

    # ── Main area (gradient via two layers) ────────────────────────────────
    # Bottom layer: deep fill
    fig.add_trace(go.Scatter(
        x=df["day"], y=df["cumulative"],
        mode="lines",
        fill="tozeroy",
        fillcolor="rgba(200,16,46,0.05)",
        line=dict(color="rgba(0,0,0,0)", width=0),
        showlegend=False, hoverinfo="skip",
    ))
    # Top layer: spline line + lighter fill
    fig.add_trace(go.Scatter(
        x=df["day"], y=df["cumulative"],
        mode="lines",
        fill="tozeroy",
        fillcolor="rgba(30,64,175,0.16)",
        line=dict(color="#1E40AF", width=2.5, shape="spline", smoothing=0.5),
        name="Cumulative jobs",
        hovertemplate="<b>%{x|%b %d}</b><br>Total: <b>%{y:,}</b><extra></extra>",
    ))

    # ── Daily bars (subtle) ─────────────────────────────────────────────────
    fig.add_trace(go.Bar(
        x=df["day"], y=df["count"],
        name="Daily new",
        marker=dict(color="rgba(29,107,72,0.28)", line=dict(width=0)),
        hovertemplate="<b>%{x|%b %d}</b><br>New jobs: <b>%{y:,}</b><extra></extra>",
    ))

    # ── Today marker ────────────────────────────────────────────────────────
    today_str = today_dt.isoformat()
    fig.add_vline(
        x=today_str,
        line=dict(color="#B45309", width=1.5, dash="dot"),
        annotation_text=f"Today · {total_now:,} jobs",
        annotation_position="top right",
        annotation_font=dict(color="#B45309", size=11, family="DM Mono"),
        annotation_bgcolor="rgba(180,83,9,0.07)",
    )

    # ── Milestone markers at 10k / 15k / 20k / current total ───────────────
    total_target = int(total_jobs) if total_jobs else total_now
    _MILESTONES = sorted({10000, 15000, 20000, total_target})
    for milestone in _MILESTONES:
        if milestone > total_now:
            continue
        # Find first date cumulative crossed milestone
        crossing = df[df["cumulative"] >= milestone]
        if crossing.empty:
            continue
        cx = crossing.iloc[0]["day"]
        cy = int(crossing.iloc[0]["cumulative"])
        fig.add_trace(go.Scatter(
            x=[cx], y=[cy],
            mode="markers+text",
            marker=dict(color="#B45309", size=8, symbol="circle",
                        line=dict(color="#F7F5F0", width=2)),
            text=[f"{milestone//1000}k"],
            textposition="top center",
            textfont=dict(size=9, color="#A8A29E", family="DM Mono"),
            showlegend=False,
            hovertemplate=f"Milestone: {milestone:,} jobs<extra></extra>",
        ))

    fig.update_layout(
        barmode="overlay",
        xaxis=dict(tickformat="%b %d", gridcolor="rgba(0,0,0,0.04)",
                   tickfont=dict(size=10, color="#A8A29E", family="DM Mono")),
        yaxis=dict(tickformat=",", gridcolor="rgba(0,0,0,0.04)",
                   tickfont=dict(size=10, color="#A8A29E", family="DM Mono")),
        legend=dict(orientation="h", y=1.09, x=0,
                    font=dict(size=11, color="#78716C")),
    )
    fig = chart(
        fig,
        title="Data Pipeline Activity — Last 30 Days",
        height=320,
        subtitle="📈 Cumulative total (spline)  ·  📊 Daily new jobs  ·  🟡 dots = milestones",
        source="JobeAI pipeline · updated continuously",
    )
    st.plotly_chart(fig, use_container_width=True)

    # ── Below-chart metrics ─────────────────────────────────────────────────
    m_c1, m_c2, m_c3 = st.columns(3)
    with m_c1:
        st.markdown(
            f'<div style="background:#F0ECE4;border:1px solid #E7E3DC;border-top:2px solid #1D6B48;'
            f'border-radius:8px;padding:12px 16px;">'
            f'<div style="font-family:\'Outfit\',sans-serif;font-size:9px;font-weight:700;color:#A8A29E;'
            f'letter-spacing:.12em;text-transform:uppercase;margin-bottom:5px;">Today</div>'
            f'<div style="font-family:\'DM Mono\',monospace;font-size:20px;'
            f'font-weight:700;color:#1D6B48;">{today_cnt:,} new</div></div>',
            unsafe_allow_html=True,
        )
    with m_c2:
        st.markdown(
            f'<div style="background:#F0ECE4;border:1px solid #E7E3DC;border-top:2px solid #1E40AF;'
            f'border-radius:8px;padding:12px 16px;">'
            f'<div style="font-family:\'Outfit\',sans-serif;font-size:9px;font-weight:700;color:#A8A29E;'
            f'letter-spacing:.12em;text-transform:uppercase;margin-bottom:5px;">7-Day Avg</div>'
            f'<div style="font-family:\'DM Mono\',monospace;font-size:20px;'
            f'font-weight:700;color:#1E40AF;">{avg_7d:,}/day</div></div>',
            unsafe_allow_html=True,
        )
    with m_c3:
        total_display = int(total_jobs) if total_jobs else total_now
        st.markdown(
            f'<div style="background:#F0ECE4;border:1px solid #E7E3DC;border-top:2px solid #C8102E;'
            f'border-radius:8px;padding:12px 16px;">'
            f'<div style="font-family:\'Outfit\',sans-serif;font-size:9px;font-weight:700;color:#A8A29E;'
            f'letter-spacing:.12em;text-transform:uppercase;margin-bottom:5px;">Total</div>'
            f'<div style="font-family:\'DM Mono\',monospace;font-size:20px;'
            f'font-weight:700;color:#C8102E;">{total_display:,}</div></div>',
            unsafe_allow_html=True,
        )


# ── Main render ────────────────────────────────────────────────────────────────

def render() -> None:
    try:
        _render_content()
    except Exception as exc:
        import traceback
        st.error(f"Market Intelligence failed to load: {exc}", icon="❌")
        with st.expander("Details"):
            st.code(traceback.format_exc())


def _render_content() -> None:
    page_header(
        "Market Intelligence",
        "The complete picture — every data point, one scrollable page",
        "📡",
    )

    # Load all data up front
    with st.spinner("Loading market data…"):
        try:
            m = queries.overview_metrics()
        except Exception as exc:
            st.error("Cannot connect to the database. Is PostgreSQL running?", icon="❌")
            logger.error("overview_metrics failed: %s", exc)
            return

        n_skills      = queries.skills_count()
        skills_df     = queries.get_top_skills(20)
        salary_df     = queries.get_salary_by_seniority()
        role_df       = queries.get_role_breakdown()
        remote_data   = queries.get_remote_breakdown()
        company_data  = queries.get_top_companies(15)
        matrix_data   = queries.get_skill_salary_matrix(20)
        timeline_data = queries.get_jobs_over_time()

    # ── Section 1: Live ribbon
    _render_ribbon(m, n_skills)

    # ── Section 2: Skills demand (Google Charts)
    _section("Skills Demand", "What the market is actually asking for")
    import pandas as pd
    _skills_list = []
    if isinstance(skills_df, pd.DataFrame) and not skills_df.empty:
        for _, _r in skills_df.head(15).iterrows():
            _skills_list.append({
                "name": str(_r["skill"]),
                "pct": int(float(_r.get("pct", 0))),
                "count": int(_r.get("mention_count", 0)),
            })
    skills_bar_chart(_skills_list, height=520)

    # ── Section 3: Salary by seniority (Google Charts)
    _section("Salary by Seniority", "What each level earns — min, median, max")
    _salary_list = []
    if isinstance(salary_df, pd.DataFrame) and not salary_df.empty:
        for _, _r in salary_df.iterrows():
            _salary_list.append({
                "seniority": str(_r["seniority"]),
                "salary_min": float(_r.get("min_sal", 0) or 0),
                "median": float(_r.get("median_sal", 0) or 0),
                "salary_max": float(_r.get("max_sal", 0) or 0),
            })
    salary_range_chart(_salary_list, height=380)

    # ── Sections 4 + 5: Role donut + Remote bars (Google Charts)
    _section("Market Composition", "How roles and work types break down across the market")
    _role_list = []
    if isinstance(role_df, pd.DataFrame) and not role_df.empty:
        for _, _r in role_df.iterrows():
            _role_list.append({
                "role_category": str(_r["role_category"]),
                "count": int(_r["count"]),
            })
    role_donut_chart(_role_list, total=int(m.get("total_jobs", 0)), height=380)
    st.markdown("<div style='height:20px;'></div>", unsafe_allow_html=True)
    remote_bar_chart(remote_data, total_jobs=int(m.get("total_jobs", 0)), height=280)

    # ── Section 6: Top hiring companies (Google Charts)
    _section("Top Hiring Companies", "Who's posting the most open roles right now")
    companies_bar_chart(company_data, height=480)

    # ── Section 7: Skill value bubble (Google Charts)
    _section("Skill Value Matrix", "Where demand meets salary — your INVEST NOW quadrant")
    bubble_chart(matrix_data, height=480)

    # ── Section 8: Jobs over time (Google Charts)
    _section("Pipeline Activity", "How the dataset grew — 30-day view")
    timeline_area_chart(timeline_data, total_jobs=int(m.get("total_jobs", 0)), height=320)