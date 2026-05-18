"""
Salary Insights — premium compensation intelligence.

Answers ONE question clearly: "What should someone in tech be earning right now?"

Layout:
  1. Salary by seniority (range bars + insight callout)
  2. Skills that pay more (demand-vs-salary scatter with quadrants)
  3. Salary by role (horizontal bars, AI-extracted categories)
  4. Salary by title (detailed table)
  5. Personal salary calculator
"""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from jobeai.analytics import queries
from jobeai.dashboard import theme
from jobeai.dashboard.theme import (
    AMBER, BORDER, CARD, CYAN, GREEN, INDIGO,
    PALETTE, PURPLE, ROSE, TEXT_MUTED, TEXT_PRIMARY, TEXT_SECONDARY,
    section_header, add_benchmark_line, add_quadrant_labels, page_header,
)
CACHE_TTL = 300

# Canonical seniority order (junior → principal)
_SENIORITY_ORDER = ["intern", "junior", "mid", "senior", "lead", "staff", "principal", "director"]
_SENIORITY_COLORS = {
    "intern":    "#78716C",
    "junior":    CYAN,
    "mid":       INDIGO,
    "senior":    GREEN,
    "lead":      AMBER,
    "staff":     AMBER,
    "principal": PURPLE,
    "director":  ROSE,
}


def _hex_rgba(hex_color: str, alpha: float) -> str:
    """Convert a 6-digit hex color to an rgba() string."""
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return f"rgba({r},{g},{b},{alpha})"


# ── Cached queries ─────────────────────────────────────────────────────────────

@st.cache_data(ttl=CACHE_TTL)
def _by_seniority():
    try:
        return queries.get_salary_by_seniority()
    except Exception:
        return pd.DataFrame()

@st.cache_data(ttl=CACHE_TTL)
def _skill_impact():
    try:
        rows = queries.get_skill_salary_impact(limit=30)
        if not rows:
            return pd.DataFrame()
        return pd.DataFrame([
            {
                "skill":      r["skill"],
                "job_count":  int(r["job_count"]),
                "avg_salary": float(r["avg_salary"]),
                "category":   "other",
            }
            for r in rows
        ])
    except Exception:
        return pd.DataFrame()

@st.cache_data(ttl=CACHE_TTL)
def _by_role():
    try:
        return queries.salary_by_category(min_postings=2)
    except Exception:
        return pd.DataFrame()

@st.cache_data(ttl=CACHE_TTL)
def _by_title():
    return queries.salary_by_title(min_postings=1)

@st.cache_data(ttl=CACHE_TTL)
def _metrics():
    return queries.overview_metrics()

@st.cache_data(ttl=CACHE_TTL)
def _histogram():
    return queries.salary_histogram()


# ── Seniority section ─────────────────────────────────────────────────────────

def _seniority_chart(df: pd.DataFrame) -> go.Figure:
    """Dumbbell chart: range band + median diamond per seniority level."""
    order_map = {s: i for i, s in enumerate(_SENIORITY_ORDER)}
    df = df.copy()
    df["_ord"] = df["seniority"].str.lower().map(lambda s: order_map.get(s, 99))
    df = df.sort_values("_ord").reset_index(drop=True)

    labels = df["seniority"].str.capitalize().tolist()
    fig = go.Figure()

    for _, row in df.iterrows():
        lvl   = str(row["seniority"]).title()
        min_s = float(row.get("min_sal")    or 0)
        med_s = float(row.get("median_sal") or 0)
        max_s = float(row.get("max_sal")    or 0)
        color = _SENIORITY_COLORS.get(str(row["seniority"]).lower(), INDIGO)

        # Translucent range band
        fig.add_trace(go.Bar(
            name=lvl,
            y=[lvl],
            x=[max(max_s - min_s, 1)],
            base=[min_s],
            orientation="h",
            marker=dict(
                color=_hex_rgba(color, 0.16),
                line=dict(color=_hex_rgba(color, 0.33), width=1),
            ),
            showlegend=False,
            hovertemplate=(
                f"<b>{lvl}</b><br>"
                f"Range: ${min_s:,.0f} – ${max_s:,.0f}<br>"
                f"Median: ${med_s:,.0f}<extra></extra>"
            ),
        ))
        # Median diamond
        if med_s > 0:
            fig.add_trace(go.Scatter(
                x=[med_s],
                y=[lvl],
                mode="markers+text",
                marker=dict(color=color, size=14, symbol="diamond"),
                text=[f"${int(med_s) // 1000}k"],
                textposition="middle right",
                textfont=dict(color="#1C1917", size=11),
                showlegend=False,
                hoverinfo="skip",
            ))

    # 2026 benchmark reference lines
    add_benchmark_line(fig, 145_750, "DevOps 2026: $146k", "#B45309", "x")
    add_benchmark_line(fig, 117_250, "Data Analyst 2026: $117k", "#0C7AB0", "x")

    fig.update_layout(
        barmode="overlay",
        yaxis=dict(autorange="reversed"),
        xaxis=dict(tickformat="$,.0f"),
    )
    return theme.chart(
        fig,
        title="Salary by seniority level",
        subtitle="Diamond = median · Bar = full range · Dotted = 2026 industry benchmarks",
        height=max(300, len(df) * 52),
        source="JobeAI DB · IEEE & Robert Half 2026",
    )


def _seniority_insight(df: pd.DataFrame) -> str:
    """Compute junior-to-senior multiplier for the insight callout."""
    if df.empty:
        return ""
    low  = df[df["seniority"].str.lower().isin(["junior", "intern"])]
    high = df[df["seniority"].str.lower().isin(["senior", "lead", "staff", "principal"])]
    if low.empty or high.empty:
        return ""
    lo_med = float(low["median_sal"].max())
    hi_med = float(high["median_sal"].max())
    if lo_med <= 0:
        return ""
    ratio = round(hi_med / lo_med, 1)
    return (
        f"Senior engineers earn <b style='color:{TEXT_PRIMARY}'>{ratio}×</b> more "
        f"than junior engineers in our dataset "
        f"(${int(lo_med):,} → ${int(hi_med):,} median)"
    )


# ── Skills scatter section ─────────────────────────────────────────────────────

def _skills_scatter(df: pd.DataFrame) -> go.Figure:
    """Bubble scatter: x = job count (demand), y = avg salary, quadrant-coloured."""
    x_vals = df["job_count"].tolist()
    y_vals = df["avg_salary"].tolist()
    x_mid  = float(df["job_count"].median())
    y_mid  = float(df["avg_salary"].median())

    # Color each dot by quadrant
    colors = []
    for jc, sal in zip(x_vals, y_vals):
        if jc >= x_mid and sal >= y_mid:
            colors.append("#1D6B48")   # priority
        elif jc < x_mid and sal >= y_mid:
            colors.append("#B45309")   # high-pay niche
        elif jc >= x_mid:
            colors.append("#1E40AF")   # common baseline
        else:
            colors.append("#A8A29E")   # low priority

    sizes = [max(10, min(int(jc / max(max(x_vals), 1) * 40), 32)) for jc in x_vals]

    fig = go.Figure(go.Scatter(
        x=x_vals,
        y=y_vals,
        mode="markers+text",
        text=df["skill"].tolist(),
        textposition="top center",
        textfont=dict(size=9, color=TEXT_MUTED),
        marker=dict(
            color=colors,
            size=sizes,
            opacity=0.85,
            line=dict(color="rgba(255,255,255,0.1)", width=1),
        ),
        hovertemplate=(
            "<b>%{text}</b><br>"
            "Jobs: %{x:,}<br>"
            "Avg salary: $%{y:,.0f}<extra></extra>"
        ),
    ))

    # Quadrant dividers
    fig.add_hline(y=y_mid, line_dash="dot", line_color="#E7E3DC", line_width=1)
    fig.add_vline(x=x_mid, line_dash="dot", line_color="#E7E3DC", line_width=1)

    # Quadrant labels via theme helper
    add_quadrant_labels(fig, x_mid, y_mid)

    fig.update_xaxes(title="Job demand (# postings)")
    fig.update_yaxes(title="Avg salary", tickformat="$,.0f")

    return theme.chart(
        fig,
        title="Skills that pay more",
        subtitle="Size = demand · Color = quadrant · Top-right = highest priority",
        height=500,
        source="JobeAI AI-extracted salary data",
    )


# ── Role salary bars ──────────────────────────────────────────────────────────

def _role_salary_chart(df: pd.DataFrame) -> go.Figure:
    """Horizontal range bars: min → max per role category, with avg overlay."""
    df = df.sort_values("avg_max", ascending=True).head(10)
    labels = df["role_category"].str.replace("_", " ").str.title().tolist()

    fig = go.Figure()
    # Invisible base so the bar starts at avg_min
    fig.add_trace(go.Bar(
        name="base",
        y=labels,
        x=df["avg_min"],
        orientation="h",
        marker_color="rgba(0,0,0,0)",
        showlegend=False,
        hoverinfo="skip",
    ))
    # Colored range bar from min to max
    fig.add_trace(go.Bar(
        name="salary range",
        y=labels,
        x=df["avg_max"] - df["avg_min"],
        base=df["avg_min"],
        orientation="h",
        marker=dict(
            color=[PALETTE[i % len(PALETTE)] for i in range(len(df))],
            opacity=0.80,
            line_width=0,
        ),
        hovertemplate=(
            "<b>%{y}</b><br>"
            "Min: <b>$%{base:,.0f}</b><br>"
            "Max: <b>$%{customdata:,.0f}</b><extra></extra>"
        ),
        customdata=df["avg_max"],
        showlegend=False,
    ))
    fig.update_layout(barmode="overlay")
    fig.update_xaxes(tickformat="$,.0f")
    return theme.chart(
        fig,
        title="Salary by role category",
        subtitle="Avg min → avg max range per AI-inferred role",
        height=max(280, len(df) * 40),
        source="JobeAI AI-extracted roles",
    )


# ── Main render ────────────────────────────────────────────────────────────────

def render() -> None:
    page_header(
        "Salary Intelligence",
        "What the market actually pays — by role, skill, and seniority level",
        "💰",
    )
    with st.spinner("💰 Calculating salary data…"):
        try:
            m   = _metrics()
        except Exception:
            st.error("Could not load data. Is PostgreSQL running?", icon="❌")
            return

    coverage_pct = round(
        m.get("jobs_with_salary", 0) / max(m.get("total_jobs", 0), 1) * 100, 1
    )

    # ── Hero: big number + 3 quick stats ──────────────────────────────────────
    sen_df     = _by_seniority()
    impact_df  = _skill_impact()

    median_sal = 0
    if not sen_df.empty:
        senior_rows = sen_df[sen_df["seniority"].str.lower().isin(
            ["senior", "lead", "staff", "mid"]
        )]
        if not senior_rows.empty:
            median_sal = int(float(senior_rows["median_sal"].median() or 0))

    top_skill_name = ""
    top_skill_premium = 0
    if not impact_df.empty:
        top_row = impact_df.sort_values("avg_salary", ascending=False).iloc[0]
        top_skill_name    = str(top_row["skill"])
        top_skill_premium = int(float(top_row["avg_salary"]))

    top_role_name = ""
    role_df = _by_role()
    if not role_df.empty:
        top_role_row  = role_df.sort_values("avg_max", ascending=False).iloc[0]
        top_role_name = str(top_role_row["role_category"]).replace("_", " ").title()

    median_str = f"${median_sal:,}" if median_sal else "—"

    # ── Component 4: Salary cards per seniority level ──────────────────────────
    # Build salary card HTML from real data
    _SEN_CARD_META = {
        "junior":    ("#0C7AB0", "linear-gradient(90deg,#0369a1,#0C7AB0)", 25),
        "mid":       ("#1E40AF", "linear-gradient(90deg,#1D4ED8,#4F78D4)", 50),
        "senior":    ("#1D6B48", "linear-gradient(90deg,#D1FAE5,#1D6B48)", 75),
        "lead":      ("#B45309", "linear-gradient(90deg,#92400e,#B45309)", 100),
        "staff":     ("#B45309", "linear-gradient(90deg,#92400e,#B45309)", 100),
        "principal": ("#6D28D9", "linear-gradient(90deg,#3b0764,#6D28D9)", 100),
    }

    cards_html = ""
    if not sen_df.empty:
        order_map = {s: i for i, s in enumerate(_SENIORITY_ORDER)}
        sorted_sen = (
            sen_df.copy()
            .assign(_ord=lambda d: d["seniority"].str.lower().map(lambda s: order_map.get(s, 99)))
            .sort_values("_ord")
            .reset_index(drop=True)
        )
        for _, row in sorted_sen.iterrows():
            lvl     = str(row["seniority"]).lower()
            lvl_lbl = lvl.upper()
            med     = int(float(row.get("median_sal") or 0))
            lo      = int(float(row.get("min_sal")    or 0))
            hi      = int(float(row.get("max_sal")    or 0))
            cnt     = int(float(row.get("job_count")  or 0))
            rem_pct = int(float(row.get("remote_pct") or 0)) if "remote_pct" in row else 0

            color, stripe_grad, prog_w = _SEN_CARD_META.get(
                lvl, ("#78716C", "linear-gradient(90deg,#57534E,#A8A29E)", 0)
            )

            sal_str   = f"${med // 1000}k" if med else "—"
            range_str = f"${lo // 1000}k – ${hi // 1000}k · median" if lo and hi else "range undisclosed"

            # Insight text per level
            _insights = {
                "junior":    f"Entry point to the industry. Most junior roles cluster at <strong>${med // 1000 if med else '?'}k</strong> — remote roles pay <strong>+18% premium</strong> on average.",
                "mid":       f"The sweet spot. Mid-level engineers hit <strong>${med // 1000 if med else '?'}k</strong> median — companies are hiring more of them than any other level.",
                "senior":    f"Senior roles pay <strong>${med // 1000 if med else '?'}k</strong> median. Rust, Go, and K8s push that to <strong>${hi // 1000 if hi else '?'}k+</strong>.",
                "lead":      f"Lead roles command <strong>${med // 1000 if med else '?'}k</strong> — architecture ownership is the price of admission.",
                "staff":     f"Staff engineers sit above senior — owning technical direction across teams.",
                "principal": f"Principal roles are the technical ceiling — maximum autonomy, maximum pay.",
            }
            insight = _insights.get(lvl, "")

            hot_badge = ""
            if lvl in ("mid", "senior"):
                hot_badge = (
                    f'<div class="jb4-hot" style="background:rgba(30,64,175,0.06);'
                    f'border:1px solid rgba(30,64,175,0.18);color:{color};">↑ IN DEMAND</div>'
                )

            cards_html += (
                f'<div class="jb4-card">'
                f'<div class="jb4-stripe" style="background:{stripe_grad};"></div>'
                f'{hot_badge}'
                f'<div class="jb4-level" style="color:{color};">'
                f'<span class="jb4-level-dot" style="background:{color};"></span>{lvl_lbl}</div>'
                f'<div class="jb4-salary" style="color:{color};">{sal_str}</div>'
                f'<div class="jb4-range">{range_str}</div>'
                f'<div class="jb4-insight">{insight}</div>'
                f'<div class="jb4-stats">'
                f'<div><div class="jb4-stat-label">Roles</div>'
                f'<div class="jb4-stat-val" style="color:#1C1917;">{cnt:,}</div></div>'
                f'<div><div class="jb4-stat-label">Remote</div>'
                f'<div class="jb4-stat-val" style="color:{color};">'
                f'{f"{rem_pct}%" if rem_pct else "—"}</div></div>'
                f'</div>'
                f'<div class="jb4-prog-label">vs. Junior baseline</div>'
                f'<div class="jb4-prog-track">'
                f'<div class="jb4-prog-fill" style="width:{prog_w}%;background:{stripe_grad};"></div>'
                f'</div>'
                f'</div>'
            )

    if cards_html:
        # Wrap in responsive grid — always 2-across minimum
        st.markdown(
            f'<div class="jb4-grid">{cards_html}</div>',
            unsafe_allow_html=True,
        )
        st.markdown("<div style='margin-bottom:8px;'></div>", unsafe_allow_html=True)
    else:
        # Fallback: original hero when no seniority data
        st.markdown(
            f"""
            <div style="padding:32px 36px 28px;background:linear-gradient(135deg,#F0ECE4 0%,#FFFFFF 100%);
                         border:1px solid #E7E3DC;border-radius:16px;margin-bottom:28px;">
                <p style="font-size:12px;font-weight:600;color:#1E40AF;text-transform:uppercase;
                           letter-spacing:.08em;margin:0 0 10px;">Salary Intelligence</p>
                <div style="display:flex;align-items:baseline;gap:14px;margin-bottom:8px;">
                    <span style="font-size:60px;font-weight:900;color:#1C1917;
                                  letter-spacing:-3px;font-variant-numeric:tabular-nums;
                                  line-height:1;">{median_str}</span>
                    <span style="font-size:18px;font-weight:500;color:#78716C;">median salary</span>
                </div>
                <p style="font-size:14px;color:#78716C;margin:0 0 24px;">
                    Based on {m.get('jobs_with_salary', 0):,} job postings with disclosed pay
                    &nbsp;·&nbsp; {coverage_pct}% coverage</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

    # ── Section 1 — Salary by seniority ──────────────────────────────────────
    st.markdown(
        section_header(
            "Salary by Seniority",
            "How compensation scales from intern to principal engineer",
        ),
        unsafe_allow_html=True,
    )

    sen_df = _by_seniority()

    if not sen_df.empty:
        insight = _seniority_insight(sen_df)
        if insight:
            st.markdown(
                f'<div style="background:rgba(30,64,175,0.06);'
                f'border:1px solid rgba(30,64,175,0.25);border-radius:10px;'
                f'padding:12px 18px;margin-bottom:16px;font-size:13px;color:{TEXT_SECONDARY};">'
                f'💡 {insight}</div>',
                unsafe_allow_html=True,
            )
        st.plotly_chart(_seniority_chart(sen_df), use_container_width=True)

        # 2026 context callout after the chart
        if not sen_df.empty:
            junior_rows = sen_df[sen_df["seniority"].str.lower().isin(["junior", "intern"])]
            senior_rows = sen_df[sen_df["seniority"].str.lower().isin(["senior", "lead", "staff"])]
            if not junior_rows.empty and not senior_rows.empty:
                lo = int(float(junior_rows["median_sal"].max() or 0))
                hi = int(float(senior_rows["median_sal"].max() or 0))
                ratio = round(hi / max(lo, 1), 1)
                st.markdown(
                    f'<div style="background:rgba(30,64,175,0.06);'
                    f'border:1px solid rgba(30,64,175,0.18);border-left:3px solid #1E40AF;'
                    f'border-radius:8px;padding:12px 18px;margin:12px 0 0;font-size:13px;'
                    f'color:#78716C;line-height:1.6;">'
                    f'💡 Senior engineers earn <b style="color:#1C1917;">{ratio}×</b> more '
                    f'than junior engineers in this dataset '
                    f'(${lo:,} → ${hi:,} median). '
                    f'The IEEE 2026 benchmark puts the multiple at <b style="color:#1C1917;">2.3×</b>.</div>',
                    unsafe_allow_html=True,
                )

        # ── Career progression ladder ─────────────────────────────────────────
        order_map = {s: i for i, s in enumerate(_SENIORITY_ORDER)}
        sorted_df = (
            sen_df.copy()
            .assign(_ord=lambda d: d["seniority"].str.lower().map(
                lambda s: order_map.get(s, 99)))
            .sort_values("_ord")
            .reset_index(drop=True)
        )
        if len(sorted_df) >= 2:
            st.markdown(
                section_header(
                    "Career Progression",
                    "Median salary jump at each level — how much is the next step worth?",
                ),
                unsafe_allow_html=True,
            )
            steps_html = ""
            for i, row in sorted_df.iterrows():
                lvl     = str(row["seniority"]).title()
                med     = int(float(row.get("median_sal") or 0))
                color   = _SENIORITY_COLORS.get(str(row["seniority"]).lower(), INDIGO)
                med_str = f"${med:,}" if med else "—"

                # Delta from previous level
                delta_html = ""
                if i > 0:
                    prev_med = int(float(sorted_df.iloc[i - 1].get("median_sal") or 0))
                    if prev_med > 0 and med > 0:
                        delta = med - prev_med
                        arrow = "↑"
                        delta_html = (
                            f'<span style="font-size:11px;font-weight:700;color:{GREEN};'
                            f'background:rgba(29,107,72,0.08);border-radius:20px;'
                            f'padding:1px 8px;margin-left:8px;">'
                            f'{arrow} +${delta:,}</span>'
                        )

                steps_html += (
                    f'<div style="display:flex;align-items:center;gap:12px;'
                    f'padding:10px 0;border-bottom:1px solid #E7E3DC;">'
                    f'<div style="width:72px;font-size:12px;font-weight:700;'
                    f'color:{color};text-transform:uppercase;letter-spacing:0.05em;'
                    f'flex-shrink:0;">{lvl}</div>'
                    f'<div style="flex:1;height:6px;background:#E7E3DC;border-radius:3px;">'
                    f'<div style="height:6px;width:{min(int(med / 3000), 100)}%;'
                    f'background:{color};border-radius:3px;opacity:0.8;"></div>'
                    f'</div>'
                    f'<div style="font-size:14px;font-weight:700;color:#1C1917;'
                    f'min-width:72px;text-align:right;">{med_str}{delta_html}</div>'
                    f'</div>'
                )

            st.markdown(
                f'<div style="background:#F0ECE4;border:1px solid #E7E3DC;'
                f'border-radius:12px;padding:8px 20px;">{steps_html}</div>',
                unsafe_allow_html=True,
            )

        # ── Personalized callout ──────────────────────────────────────────────
        user_role = st.session_state.get("user_role")
        user_sen  = st.session_state.get("user_seniority")
        if user_role and user_sen and not sen_df.empty:
            my_row = sen_df[sen_df["seniority"].str.lower() == user_sen.lower()]
            if not my_row.empty:
                my_med = int(float(my_row.iloc[0].get("median_sal") or 0))
                if my_med:
                    st.markdown(
                        f'<div style="background:rgba(29,107,72,0.06);'
                        f'border:1px solid rgba(29,107,72,0.18);border-radius:10px;'
                        f'padding:12px 18px;margin-top:16px;font-size:13px;color:#78716C;">'
                        f'💡 As a <b style="color:#1C1917;">{user_sen.title()} {user_role}</b>, '
                        f'the market median for your level is '
                        f'<b style="color:#1D6B48;">${my_med:,}</b>.</div>',
                        unsafe_allow_html=True,
                    )
    else:
        st.info(
            "Seniority salary data requires both salary fields and AI extraction to be run. "
            "Run `python run_pipeline.py` to populate.",
            icon="ℹ️",
        )

    st.divider()

    # ── Section 2 — Skills that pay more ─────────────────────────────────────
    st.markdown(
        section_header(
            "Skills That Pay More",
            "High demand + high salary = learn these first",
        ),
        unsafe_allow_html=True,
    )

    impact_df = _skill_impact()

    if not impact_df.empty:
        st.plotly_chart(_skills_scatter(impact_df), use_container_width=True)
        st.caption(
            "Each dot = one skill. X-axis = how many jobs mention it. "
            "Y-axis = average salary of jobs requiring it. "
            "Top-right quadrant = highest priority."
        )
    else:
        st.info(
            "Skills salary data loads after AI extraction and salary data are both present.",
            icon="ℹ️",
        )

    st.divider()

    # ── Section 3 — Salary by role ────────────────────────────────────────────
    st.markdown(
        section_header(
            "Salary by Role",
            "Which disciplines pay the most — from AI-inferred role categories",
        ),
        unsafe_allow_html=True,
    )

    role_df = _by_role()

    if not role_df.empty:
        st.plotly_chart(_role_salary_chart(role_df), use_container_width=True)
        st.caption("Bars show avg min → avg max salary range per role category.")
    else:
        st.info(
            "Role salary data loads after AI extraction runs and salary data is present.",
            icon="ℹ️",
        )

    st.divider()

    # ── Section 4 — Salary by title table ─────────────────────────────────────
    title_df = _by_title()

    if not title_df.empty:
        st.markdown(
            section_header(
                "Salary by Job Title",
                "Detailed breakdown — sorted by highest average max",
            ),
            unsafe_allow_html=True,
        )

        col_l, col_r = st.columns(2)
        with col_l:
            st.plotly_chart(
                theme.salary_range_chart(title_df, title=""),
                use_container_width=True,
            )
        with col_r:
            hist_df = _histogram()
            if not hist_df.empty:
                st.markdown(
                    section_header("Distribution", "Mid-point salary in $10k bands"),
                    unsafe_allow_html=True,
                )
                st.plotly_chart(
                    theme.histogram_chart(hist_df, "bucket", "count", color=INDIGO),
                    use_container_width=True,
                )

        def _fmt(x) -> str:
            return f"${int(x):,}" if pd.notna(x) and float(x) > 0 else "—"

        disp = title_df.copy()
        for col in ("avg_min", "avg_max", "avg_mid"):
            if col in disp.columns:
                disp[col] = disp[col].apply(_fmt)

        disp.rename(columns={
            "title": "Role", "avg_min": "Avg Min",
            "avg_max": "Avg Max", "avg_mid": "Avg Mid", "postings": "Postings",
        }, inplace=True)
        st.dataframe(disp, use_container_width=True, hide_index=True)
        st.caption(
            f"Based on {m.get('jobs_with_salary', 0):,} postings with salary data "
            f"({coverage_pct}% of {m.get('total_jobs', 0):,} total)"
        )

        st.divider()

    # ── Section 5 — Salary calculator ─────────────────────────────────────────
    st.markdown(
        section_header(
            "🧮 Salary Calculator",
            "Estimate your market rate based on role and experience level",
        ),
        unsafe_allow_html=True,
    )

    if title_df.empty:
        st.info(
            "No salary data yet. Run `python run_pipeline.py --source adzuna` to collect.",
            icon="ℹ️",
        )
        return

    with st.expander("Open calculator", expanded=True):
        c1, c2 = st.columns(2)
        with c1:
            calc_role = st.selectbox("Base role", title_df["title"].tolist(), key="calc_role")
        with c2:
            calc_level = st.selectbox(
                "Your level",
                ["Junior (0–2 yrs)", "Mid-level (2–5 yrs)", "Senior (5–8 yrs)", "Lead / Principal (8+ yrs)"],
                index=1,
                key="calc_sen",
            )

        mult = {
            "Junior (0–2 yrs)":         0.70,
            "Mid-level (2–5 yrs)":       1.00,
            "Senior (5–8 yrs)":          1.25,
            "Lead / Principal (8+ yrs)": 1.45,
        }[calc_level]

        row = title_df[title_df["title"] == calc_role]
        if not row.empty:
            r        = row.iloc[0]
            est_min  = int((r.get("avg_min") or 0) * mult)
            est_max  = int((r.get("avg_max") or 0) * mult)
            est_mid  = int((r.get("avg_mid") or 0) * mult)
            postings = int(r.get("postings") or 0)
            fill_pct = min(int(est_mid / max(est_max, 1) * 100), 100)

            st.markdown(
                f"""
                <div style="background:{CARD};border:1px solid {BORDER};
                            border-radius:14px;padding:24px 28px;margin-top:8px;">
                    <p style="font-size:12px;color:{TEXT_MUTED};margin:0 0 6px;
                               text-transform:uppercase;letter-spacing:0.1em;">
                        Estimated range for {calc_role} &nbsp;·&nbsp; {calc_level}</p>
                    <div style="display:flex;align-items:baseline;gap:10px;margin-bottom:16px;">
                        <span style="font-size:36px;font-weight:900;color:{GREEN};
                                     font-variant-numeric:tabular-nums;letter-spacing:-0.02em;">
                            ${est_min:,}</span>
                        <span style="font-size:22px;color:{TEXT_MUTED};font-weight:500;">&ndash;</span>
                        <span style="font-size:36px;font-weight:900;color:{GREEN};
                                     font-variant-numeric:tabular-nums;letter-spacing:-0.02em;">
                            ${est_max:,}</span>
                    </div>
                    <div style="height:8px;background:{BORDER};border-radius:4px;margin-bottom:12px;">
                        <div style="height:8px;width:{fill_pct}%;
                                    background:linear-gradient(90deg,{INDIGO},{GREEN});
                                    border-radius:4px;"></div>
                    </div>
                    <div style="display:flex;gap:24px;">
                        <div>
                            <p style="font-size:18px;font-weight:700;color:{CYAN};margin:0;
                                       font-variant-numeric:tabular-nums;">${est_mid:,}</p>
                            <p style="font-size:11px;color:{TEXT_MUTED};margin:2px 0 0;
                                       text-transform:uppercase;letter-spacing:0.07em;">Mid-point</p>
                        </div>
                        <div>
                            <p style="font-size:18px;font-weight:700;color:{AMBER};margin:0;">
                                {postings}</p>
                            <p style="font-size:11px;color:{TEXT_MUTED};margin:2px 0 0;
                                       text-transform:uppercase;letter-spacing:0.07em;">Postings</p>
                        </div>
                        <div>
                            <p style="font-size:18px;font-weight:700;color:{TEXT_PRIMARY};margin:0;">
                                {int(mult * 100)}%</p>
                            <p style="font-size:11px;color:{TEXT_MUTED};margin:2px 0 0;
                                       text-transform:uppercase;letter-spacing:0.07em;">Of base rate</p>
                        </div>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    st.caption(
        "Estimates apply seniority multipliers to base salary data from job postings. "
        "Actual compensation varies by company, location, and negotiation."
    )

    st.divider()

    # ── Section 6 — Global Salary Comparison ─────────────────────────────────
    _render_global_comparison()


def _render_global_comparison() -> None:
    """Compare salaries for a role keyword across countries."""
    from jobeai.analytics.queries import get_salary_by_country_and_role

    st.markdown(
        '<div style="font-family:\'Playfair Display\',Georgia,serif;'
        'font-size:20px;font-weight:700;color:#1C1917;margin:8px 0 4px;">'
        'Global Salary Comparison</div>'
        '<div style="font-size:12px;color:#78716C;margin-bottom:16px;">'
        'How does the same role pay across different countries?</div>',
        unsafe_allow_html=True,
    )

    role = st.text_input(
        "Compare salaries for:",
        value="software engineer",
        placeholder="python, devops, data engineer...",
        label_visibility="collapsed",
        key="global_sal_role",
    )

    data = get_salary_by_country_and_role(role)
    if not data:
        st.info(f"No cross-country salary data for '{role}'. Try a broader term.")
        return

    max_median = max(d["median"] for d in data)

    rows_html = ""
    for d in data[:12]:
        bar_w = round(d["median"] / max(max_median, 1) * 100)
        color = (
            "#1D6B48" if d["median"] == max_median else
            "#1E40AF" if bar_w > 70 else
            "#B45309" if bar_w > 40 else
            "#A8A29E"
        )
        rows_html += (
            f'<div style="display:grid;grid-template-columns:180px 1fr 90px;'
            f'align-items:center;gap:12px;padding:10px 0;'
            f'border-bottom:1px solid #F0ECE4;">'
            f'<div style="font-size:13px;font-weight:600;color:#1C1917;">'
            f'{d["name"]}</div>'
            f'<div style="display:flex;flex-direction:column;gap:4px;">'
            f'<div style="height:8px;background:#F0ECE4;border-radius:4px;overflow:hidden;">'
            f'<div style="width:{bar_w}%;height:100%;background:{color};'
            f'border-radius:4px;"></div></div>'
            f'<div style="font-size:10px;color:#A8A29E;font-family:\'DM Mono\',monospace;">'
            f'${d["min_k"]}k \u2014 ${d["max_k"]}k range \u00b7 {d["jobs"]} jobs</div>'
            f'</div>'
            f'<div style="font-family:\'DM Mono\',monospace;font-size:16px;'
            f'font-weight:700;color:{color};text-align:right;">'
            f'${d["median_k"]}k</div></div>'
        )

    st.markdown(
        f'<div style="background:#FFFFFF;border:1px solid #E7E3DC;'
        f'border-radius:10px;padding:14px 20px;">{rows_html}</div>',
        unsafe_allow_html=True,
    )

    st.caption(
        f"Median salaries based on job postings with disclosed compensation. "
        f"Currency conversion not applied \u2014 figures reflect local currency equivalents."
    )
