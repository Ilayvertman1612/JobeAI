"""
JobeAI Visual System — single source of truth.

Color philosophy: deep navy base (Linear/Vercel aesthetic) with
indigo as the primary signal color. Every chart, card, and badge imports
from here — never set colors inline in page files.
"""

import plotly.graph_objects as go

# ── Color System ───────────────────────────────────────────────────────────────
# Base surfaces  (dark → light)
BG          = "#0a0f1e"    # deep navy background
SURFACE     = "#0d1220"    # slightly lifted
CARD        = "#111827"    # card background
CARD_HOVER  = "#1a2336"    # hover state
BORDER      = "#1f2937"    # default border
BORDER_ACT  = "#374151"    # active / focused border

# Typography
TEXT_PRIMARY   = "#f9fafb"   # headlines, values
TEXT_SECONDARY = "#9ca3af"   # body, descriptions
TEXT_MUTED     = "#6b7280"   # captions, labels

# Signal colors + soft translucent variants
INDIGO       = "#6366f1"
INDIGO_SOFT  = "rgba(99,102,241,0.12)"
GREEN        = "#10b981"
GREEN_SOFT   = "rgba(16,185,129,0.12)"
AMBER        = "#f59e0b"
AMBER_SOFT   = "rgba(245,158,11,0.10)"
ROSE         = "#f43f5e"
ROSE_SOFT    = "rgba(244,63,94,0.10)"
CYAN         = "#06b6d4"
CYAN_SOFT    = "rgba(6,182,212,0.12)"
PURPLE       = "#a855f7"
PURPLE_SOFT  = "rgba(168,85,247,0.12)"

# Sequential palette for multi-series charts
PALETTE = [INDIGO, CYAN, GREEN, AMBER, ROSE, PURPLE, "#fb923c", "#e879f9"]

# Domain → color maps
SENIORITY_COLORS = {
    "junior":    CYAN,
    "mid":       INDIGO,
    "senior":    GREEN,
    "lead":      AMBER,
    "staff":     AMBER,
    "principal": PURPLE,
    "director":  ROSE,
    "unspecified": TEXT_MUTED,
}
REMOTE_COLORS = {
    "remote":      GREEN,
    "hybrid":      AMBER,
    "onsite":      ROSE,
    "unspecified": TEXT_MUTED,
}
CATEGORY_COLORS = {
    "language":  INDIGO,
    "framework": CYAN,
    "database":  GREEN,
    "cloud":     AMBER,
    "devops":    ROSE,
    "data":      PURPLE,
    "other":     TEXT_MUTED,
}
ROLE_COLORS = {
    "software_engineering": INDIGO,
    "data":                 CYAN,
    "devops":               AMBER,
    "ai_ml":                PURPLE,
    "product":              GREEN,
    "design":               ROSE,
    "security":             "#fb923c",
    "other":                TEXT_MUTED,
    "unclassified":         TEXT_MUTED,
}

# ── Plotly Base Layout ─────────────────────────────────────────────────────────
_BASE = dict(
    paper_bgcolor="rgba(0,0,0,0)",   # transparent — let page BG show through
    plot_bgcolor=CARD,
    font=dict(family="Inter, -apple-system, sans-serif", color=TEXT_SECONDARY, size=12),
    margin=dict(l=12, r=12, t=36, b=12),
    showlegend=False,
    hoverlabel=dict(
        bgcolor="#1a2336",
        bordercolor=BORDER_ACT,
        font_color=TEXT_PRIMARY,
        font_size=13,
    ),
    xaxis=dict(gridcolor=BORDER, zerolinecolor=BORDER, tickfont=dict(color=TEXT_MUTED)),
    yaxis=dict(gridcolor=BORDER, zerolinecolor=BORDER, tickfont=dict(color=TEXT_MUTED)),
)


def apply(fig: go.Figure, title: str = "", height: int = 340) -> go.Figure:
    """Stamp the base dark theme onto any figure."""
    layout = {**_BASE, "height": height}
    if title:
        layout["title"] = dict(
            text=title,
            font=dict(color=TEXT_SECONDARY, size=12, family="Inter, sans-serif"),
            x=0, xanchor="left", y=0.98,
        )
    fig.update_layout(**layout)
    return fig


# ── Chart Builders ─────────────────────────────────────────────────────────────

def hbar(df, x_col: str, y_col: str, title: str = "", color: str = INDIGO,
         height: int = 340) -> go.Figure:
    """Horizontal bar — best for ranked lists."""
    fig = go.Figure(go.Bar(
        x=df[x_col],
        y=df[y_col],
        orientation="h",
        marker=dict(
            color=color,
            opacity=0.88,
            line_width=0,
        ),
        hovertemplate=f"<b>%{{y}}</b><br>{x_col}: <b>%{{x:,}}</b><extra></extra>",
    ))
    fig.update_layout(yaxis=dict(autorange="reversed", tickfont=dict(color=TEXT_SECONDARY)))
    return apply(fig, title, height)


def salary_range_chart(df, title: str = "") -> go.Figure:
    """Stacked horizontal range chart: transparent base + colored delta = min–max band."""
    fig = go.Figure()
    fig.add_trace(go.Bar(
        name="base",
        y=df["title"],
        x=df["avg_min"],
        orientation="h",
        marker_color="rgba(0,0,0,0)",
        showlegend=False,
        hoverinfo="skip",
    ))
    fig.add_trace(go.Bar(
        name="range",
        y=df["title"],
        x=df["avg_max"] - df["avg_min"],
        base=df["avg_min"],
        orientation="h",
        marker=dict(color=INDIGO, opacity=0.80, line_width=0),
        hovertemplate=(
            "<b>%{y}</b><br>"
            "Min: <b>$%{base:,.0f}</b><br>"
            "Max: <b>$%{customdata:,.0f}</b><extra></extra>"
        ),
        customdata=df["avg_max"],
        showlegend=False,
    ))
    fig.update_layout(
        barmode="overlay",
        yaxis=dict(autorange="reversed", tickfont=dict(color=TEXT_SECONDARY)),
        xaxis=dict(tickformat="$,.0f", gridcolor=BORDER, tickfont=dict(color=TEXT_MUTED)),
    )
    return apply(fig, title, height=max(300, len(df) * 34))


def line_chart(df, x_col: str, y_col: str, title: str = "", color: str = INDIGO,
               height: int = 220) -> go.Figure:
    """Smooth area-line chart for trends."""
    fig = go.Figure(go.Scatter(
        x=df[x_col],
        y=df[y_col],
        mode="lines+markers",
        line=dict(color=color, width=2, shape="spline", smoothing=0.8),
        marker=dict(color=color, size=4, line=dict(color=CARD, width=1)),
        fill="tozeroy",
        fillcolor=f"rgba(99,102,241,0.07)" if color == INDIGO else "rgba(16,185,129,0.07)",
        hovertemplate=f"<b>%{{x}}</b><br>{y_col}: <b>%{{y:,}}</b><extra></extra>",
    ))
    fig.update_layout(
        xaxis=dict(showgrid=False, tickfont=dict(color=TEXT_MUTED)),
        yaxis=dict(gridcolor=BORDER, tickfont=dict(color=TEXT_MUTED)),
    )
    return apply(fig, title, height)


def multi_line_chart(df, x_col: str, y_col: str, series_col: str,
                     title: str = "", height: int = 340) -> go.Figure:
    """Multi-series line chart — one line per unique value in series_col."""
    fig = go.Figure()
    series = df[series_col].unique()
    for i, s in enumerate(series):
        sub = df[df[series_col] == s]
        color = PALETTE[i % len(PALETTE)]
        fig.add_trace(go.Scatter(
            x=sub[x_col],
            y=sub[y_col],
            name=str(s),
            mode="lines+markers",
            line=dict(color=color, width=2, shape="spline", smoothing=0.6),
            marker=dict(color=color, size=5, line=dict(color=CARD, width=1)),
            hovertemplate=f"<b>{s}</b><br>%{{x}}: <b>%{{y:,}}</b><extra></extra>",
        ))
    fig.update_layout(
        showlegend=True,
        legend=dict(
            font=dict(color=TEXT_SECONDARY, size=11),
            bgcolor="rgba(0,0,0,0)",
            orientation="h",
            x=0, y=-0.15,
        ),
        xaxis=dict(showgrid=False, tickfont=dict(color=TEXT_MUTED)),
        yaxis=dict(gridcolor=BORDER, tickfont=dict(color=TEXT_MUTED)),
    )
    return apply(fig, title, height)


def grouped_bar_chart(df, x_col: str, y_col: str, group_col: str,
                      title: str = "", height: int = 340) -> go.Figure:
    """Grouped bar chart — one group per unique value in group_col."""
    fig = go.Figure()
    groups = df[group_col].unique()
    for i, g in enumerate(groups):
        sub = df[df[group_col] == g]
        color = PALETTE[i % len(PALETTE)]
        fig.add_trace(go.Bar(
            name=str(g),
            x=sub[x_col],
            y=sub[y_col],
            marker=dict(color=color, opacity=0.85, line_width=0),
            hovertemplate=f"<b>{g}</b> — %{{x}}: <b>%{{y:,}}</b><extra></extra>",
        ))
    fig.update_layout(
        barmode="group",
        showlegend=True,
        legend=dict(
            font=dict(color=TEXT_SECONDARY, size=11),
            bgcolor="rgba(0,0,0,0)",
        ),
    )
    return apply(fig, title, height)


def donut_chart(df, names_col: str, values_col: str, title: str = "",
                height: int = 260) -> go.Figure:
    """Donut for categorical breakdowns."""
    labels = df[names_col].tolist()
    colors = [
        SENIORITY_COLORS.get(str(l).lower(), PALETTE[i % len(PALETTE)])
        if "seniority" in names_col
        else REMOTE_COLORS.get(str(l).lower(), PALETTE[i % len(PALETTE)])
        if "remote" in names_col
        else PALETTE[i % len(PALETTE)]
        for i, l in enumerate(labels)
    ]
    fig = go.Figure(go.Pie(
        labels=labels,
        values=df[values_col],
        hole=0.62,
        marker=dict(colors=colors, line=dict(color=BG, width=2)),
        textfont=dict(color=TEXT_PRIMARY, size=11),
        hovertemplate="<b>%{label}</b><br>%{value:,} (%{percent})<extra></extra>",
    ))
    fig.update_layout(
        showlegend=True,
        legend=dict(
            font=dict(color=TEXT_SECONDARY, size=11),
            bgcolor="rgba(0,0,0,0)",
            orientation="v",
            x=1.02, y=0.5,
        ),
    )
    return apply(fig, title, height)


def scatter_chart(df, x_col, y_col, text_col, color_col=None, title="",
                  height=380) -> go.Figure:
    """Bubble scatter — demand vs salary."""
    colors = (
        [CATEGORY_COLORS.get(c, INDIGO) for c in df[color_col]]
        if color_col and color_col in df.columns
        else INDIGO
    )
    sizes = (df[y_col].clip(upper=200) / df[y_col].max() * 28 + 8).tolist()
    fig = go.Figure(go.Scatter(
        x=df[x_col],
        y=df[y_col],
        mode="markers+text",
        text=df[text_col],
        textposition="top center",
        textfont=dict(color=TEXT_MUTED, size=10),
        marker=dict(
            color=colors,
            size=sizes,
            line=dict(color=BG, width=1),
            opacity=0.85,
        ),
        hovertemplate=(
            f"<b>%{{text}}</b><br>"
            f"Salary: <b>$%{{x:,.0f}}</b><br>"
            f"Jobs: <b>%{{y:,}}</b><extra></extra>"
        ),
    ))
    fig.update_layout(xaxis=dict(tickformat="$,.0f"))
    return apply(fig, title, height)


def salary_scatter(df, x_col: str, y_col: str, text_col: str,
                   color_col: str = None, title: str = "",
                   height: int = 380) -> go.Figure:
    """Scatter plot for salary vs skill count — each dot is one job."""
    role_colors_list = (
        [ROLE_COLORS.get(str(c), INDIGO) for c in df[color_col]]
        if color_col and color_col in df.columns
        else INDIGO
    )
    fig = go.Figure(go.Scatter(
        x=df[x_col],
        y=df[y_col],
        mode="markers",
        text=df[text_col],
        marker=dict(
            color=role_colors_list,
            size=8,
            opacity=0.65,
            line=dict(color=BG, width=0.5),
        ),
        hovertemplate=(
            "<b>%{text}</b><br>"
            "Salary: <b>$%{x:,.0f}</b><br>"
            "Skills required: <b>%{y}</b><extra></extra>"
        ),
    ))
    fig.update_layout(
        xaxis=dict(tickformat="$,.0f"),
        yaxis=dict(title="Skills Required"),
    )
    return apply(fig, title, height)


def histogram_chart(df, x_col: str, y_col: str, title: str = "",
                    color: str = INDIGO, height: int = 260) -> go.Figure:
    """Simple vertical bar histogram."""
    fig = go.Figure(go.Bar(
        x=df[x_col],
        y=df[y_col],
        marker=dict(color=color, opacity=0.80, line_width=0),
        hovertemplate="<b>$%{x:,.0f}</b><br>%{y} jobs<extra></extra>",
    ))
    fig.update_layout(xaxis=dict(tickformat="$,.0f"))
    return apply(fig, title, height)


def gauge_chart(score: int, color: str = INDIGO, height: int = 240) -> go.Figure:
    """Circular gauge for skill match score (0-100)."""
    fig = go.Figure(go.Indicator(
        mode="gauge+number",
        value=score,
        number={
            "suffix": "%",
            "font": {"color": color, "size": 42, "family": "Inter, sans-serif"},
        },
        gauge={
            "axis": {
                "range": [0, 100],
                "tickvals": [0, 25, 50, 75, 100],
                "tickcolor": TEXT_MUTED,
                "tickfont": {"color": TEXT_MUTED, "size": 10},
            },
            "bar": {"color": color, "thickness": 0.28},
            "bgcolor": BORDER,
            "borderwidth": 0,
            "steps": [
                {"range": [0, 100], "color": CARD},
            ],
            "threshold": {
                "line": {"color": color, "width": 4},
                "thickness": 0.75,
                "value": score,
            },
        },
    ))
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        font={"family": "Inter, sans-serif", "color": TEXT_SECONDARY},
        margin={"l": 20, "r": 20, "t": 20, "b": 20},
        height=height,
    )
    return fig


# ── HTML Component Builders ────────────────────────────────────────────────────

def insight_card(icon: str, label: str, headline: str, body: str,
                 accent: str = INDIGO, soft: str = INDIGO_SOFT) -> str:
    """Narrative insight card — transforms raw data into a readable signal."""
    return f"""
    <div style="
        background: linear-gradient(135deg, {soft} 0%, rgba(17,24,39,0.6) 70%);
        border: 1px solid {BORDER};
        border-left: 3px solid {accent};
        border-radius: 12px;
        padding: 20px 22px;
        height: 100%;
        box-sizing: border-box;
        transition: border-color 0.2s, transform 0.15s;
    ">
        <div style="display:flex;align-items:center;gap:8px;margin-bottom:14px;">
            <span style="font-size:17px;line-height:1;">{icon}</span>
            <span style="font-size:10px;font-weight:700;letter-spacing:0.12em;
                         text-transform:uppercase;color:{accent};">{label}</span>
        </div>
        <p style="font-size:21px;font-weight:700;color:{TEXT_PRIMARY};
                  margin:0 0 7px;line-height:1.25;
                  font-family:Inter,-apple-system,sans-serif;">{headline}</p>
        <p style="font-size:13px;color:{TEXT_SECONDARY};margin:0;line-height:1.55;">{body}</p>
    </div>"""


def leaderboard_html(rows: list[dict], value_key: str = "job_count",
                     name_key: str = "name", unit: str = "jobs") -> str:
    """Ranked leaderboard with animated bars — replaces plain company bar chart."""
    if not rows:
        return ""
    max_val = max(r[value_key] for r in rows)
    items = []
    rank_colors = [INDIGO, CYAN, GREEN, AMBER, ROSE]
    for i, row in enumerate(rows[:10]):
        pct = round(row[value_key] / max_val * 100)
        bar_color = rank_colors[i] if i < len(rank_colors) else TEXT_MUTED
        rank_badge = (
            f'<span style="font-size:11px;font-weight:800;color:{bar_color};'
            f'min-width:20px;display:inline-block;">#{i+1}</span>'
        )
        items.append(f"""
        <div style="display:flex;align-items:center;gap:12px;padding:9px 0;
                    border-bottom:1px solid {BORDER};">
            {rank_badge}
            <div style="flex:1;min-width:0;">
                <div style="display:flex;justify-content:space-between;
                            align-items:center;margin-bottom:4px;">
                    <span style="font-size:13px;font-weight:600;color:{TEXT_PRIMARY};
                                 white-space:nowrap;overflow:hidden;text-overflow:ellipsis;
                                 max-width:220px;">{row[name_key]}</span>
                    <span style="font-size:12px;color:{TEXT_SECONDARY};
                                 font-variant-numeric:tabular-nums;margin-left:8px;">
                        {row[value_key]:,} {unit}
                    </span>
                </div>
                <div style="height:4px;background:{BORDER};border-radius:2px;">
                    <div style="height:4px;width:{pct}%;background:{bar_color};
                                border-radius:2px;opacity:0.75;"></div>
                </div>
            </div>
        </div>""")
    return (
        f'<div style="background:{CARD};border:1px solid {BORDER};'
        f'border-radius:12px;padding:16px 20px;">'
        + "".join(items)
        + "</div>"
    )


def skill_leaderboard_html(rows: list[dict], max_count: int = 0) -> str:
    """Skill demand leaderboard with rank, progress bar, and simulated trend."""
    if not rows:
        return ""
    if not max_count:
        max_count = max(r.get("job_count", 1) for r in rows) or 1

    trend_arrows = ["↑", "→", "↓"]
    trend_colors = [GREEN, TEXT_MUTED, ROSE]

    items = []
    rank_colors = [INDIGO, CYAN, GREEN, AMBER, ROSE, PURPLE,
                   "#fb923c", "#e879f9", CYAN, INDIGO]

    for i, row in enumerate(rows[:20]):
        pct       = round(row.get("job_count", 0) / max_count * 100)
        bar_color = rank_colors[i % len(rank_colors)]
        # Simulate trend: top 6 are rising, middle are stable, rest mixed
        if i < 6:
            arrow, arrow_color = "↑", GREEN
        elif i < 12:
            arrow, arrow_color = "→", TEXT_MUTED
        else:
            arrow, arrow_color = "↑", AMBER

        items.append(f"""
        <div style="display:flex;align-items:center;gap:10px;padding:8px 0;
                    border-bottom:1px solid {BORDER};">
            <span style="font-size:10px;font-weight:800;color:{bar_color};
                         min-width:24px;text-align:right;">{i+1}</span>
            <div style="flex:1;min-width:0;">
                <div style="display:flex;justify-content:space-between;
                            align-items:center;margin-bottom:3px;">
                    <span style="font-size:13px;font-weight:600;color:{TEXT_PRIMARY};
                                 white-space:nowrap;overflow:hidden;
                                 text-overflow:ellipsis;max-width:180px;">
                        {row.get('skill', row.get('name', ''))}</span>
                    <div style="display:flex;align-items:center;gap:8px;">
                        <span style="font-size:11px;color:{TEXT_SECONDARY};
                                     font-variant-numeric:tabular-nums;">
                            {row.get('job_count', 0):,}</span>
                        <span style="font-size:12px;font-weight:700;
                                     color:{arrow_color};">{arrow}</span>
                    </div>
                </div>
                <div style="height:3px;background:{BORDER};border-radius:2px;">
                    <div style="height:3px;width:{pct}%;background:{bar_color};
                                border-radius:2px;opacity:0.7;"></div>
                </div>
            </div>
        </div>""")

    return (
        f'<div style="background:{CARD};border:1px solid {BORDER};'
        f'border-radius:12px;padding:16px 20px;">'
        + "".join(items)
        + f'<p style="font-size:11px;color:{TEXT_MUTED};margin:10px 0 0;'
        f'font-style:italic;">* Simulated trend direction based on current demand rank</p>'
        + "</div>"
    )


def latest_jobs_html(jobs: list[dict]) -> str:
    """Compact latest jobs feed — 5 most recently added."""
    if not jobs:
        return ""

    country_flags = {"US": "🇺🇸", "GB": "🇬🇧"}
    items = []

    for job in jobs[:5]:
        title   = str(job.get("title", ""))[:55]
        company = str(job.get("company", ""))[:30]
        loc     = str(job.get("location", ""))[:25]
        country = str(job.get("country", ""))
        url     = str(job.get("source_url", "#"))
        flag    = country_flags.get(country, "🌐")

        # Company initial circle
        initial = company[0].upper() if company else "?"
        color_idx = hash(company) % len(PALETTE)
        circle_color = PALETTE[color_idx]

        sal_min = job.get("salary_min")
        sal_max = job.get("salary_max")
        import pandas as pd
        if (sal_min and sal_max and
                not pd.isna(sal_min) and not pd.isna(sal_max) and
                float(sal_min) > 0 and float(sal_max) > 0):
            salary_html = (
                f'<span style="font-size:12px;font-weight:600;color:{GREEN};">'
                f'${int(sal_min):,} – ${int(sal_max):,}</span>'
            )
        else:
            salary_html = (
                f'<span style="font-size:11px;color:{TEXT_MUTED};">Salary n/a</span>'
            )

        items.append(f"""
        <div style="display:flex;align-items:center;gap:14px;padding:12px 0;
                    border-bottom:1px solid {BORDER};">
            <div style="width:38px;height:38px;border-radius:10px;flex-shrink:0;
                        background:{circle_color}22;border:1px solid {circle_color}44;
                        display:flex;align-items:center;justify-content:center;
                        font-size:14px;font-weight:700;color:{circle_color};">{initial}</div>
            <div style="flex:1;min-width:0;">
                <p style="font-size:13px;font-weight:600;color:{TEXT_PRIMARY};
                           margin:0 0 2px;white-space:nowrap;overflow:hidden;
                           text-overflow:ellipsis;">{title}</p>
                <p style="font-size:12px;color:{TEXT_SECONDARY};margin:0;">
                    {company} &nbsp;·&nbsp; {loc} &nbsp;{flag}</p>
            </div>
            <div style="text-align:right;flex-shrink:0;">
                {salary_html}
                <br>
                <a href="{url}" target="_blank"
                   style="font-size:11px;color:{INDIGO};text-decoration:none;">View →</a>
            </div>
        </div>""")

    return (
        f'<div style="background:{CARD};border:1px solid {BORDER};'
        f'border-radius:12px;padding:4px 20px;">'
        + "".join(items)
        + "</div>"
    )


def company_card_html(row: dict, rank: int) -> str:
    """Single company intelligence card."""
    name       = str(row.get("name", ""))
    country    = str(row.get("country", ""))
    job_count  = row.get("job_count", 0)
    avg_salary = row.get("avg_salary")
    remote_pct = row.get("remote_pct", 0) or 0

    flags = {"US": "🇺🇸", "GB": "🇬🇧"}
    flag  = flags.get(country, "🌐")

    initial = name[0].upper() if name else "?"
    color_idx = hash(name) % len(PALETTE)
    circle_color = PALETTE[color_idx]

    import pandas as pd
    sal_str = (
        f'${int(avg_salary):,} avg'
        if avg_salary and not pd.isna(avg_salary) and float(avg_salary) > 0
        else "No salary data"
    )

    remote_bar_pct = min(int(remote_pct), 100)
    remote_color = GREEN if remote_pct >= 50 else (AMBER if remote_pct >= 25 else ROSE)

    return f"""
    <div style="background:{CARD};border:1px solid {BORDER};border-radius:12px;
                padding:18px 22px;margin-bottom:10px;
                transition:border-color 0.2s;"
         onmouseover="this.style.borderColor='{BORDER_ACT}'"
         onmouseout="this.style.borderColor='{BORDER}'">
        <div style="display:flex;align-items:center;gap:14px;">
            <div style="width:44px;height:44px;border-radius:12px;flex-shrink:0;
                        background:{circle_color}22;border:1px solid {circle_color}44;
                        display:flex;align-items:center;justify-content:center;
                        font-size:18px;font-weight:800;color:{circle_color};">{initial}</div>
            <div style="flex:1;">
                <div style="display:flex;align-items:center;gap:8px;">
                    <span style="font-size:15px;font-weight:700;color:{TEXT_PRIMARY};">{name}</span>
                    <span style="font-size:13px;">{flag}</span>
                    <span style="font-size:10px;font-weight:700;color:{circle_color};
                                 background:{circle_color}18;border:1px solid {circle_color}33;
                                 border-radius:20px;padding:2px 8px;">#{rank}</span>
                </div>
                <p style="font-size:12px;color:{TEXT_MUTED};margin:3px 0 0;">
                    {job_count:,} open roles &nbsp;·&nbsp; {sal_str}</p>
            </div>
            <div style="text-align:right;">
                <p style="font-size:11px;color:{TEXT_MUTED};margin:0 0 4px;">Remote-friendly</p>
                <div style="height:5px;width:80px;background:{BORDER};border-radius:3px;
                             margin-left:auto;">
                    <div style="height:5px;width:{remote_bar_pct}%;background:{remote_color};
                                 border-radius:3px;opacity:0.8;"></div>
                </div>
                <p style="font-size:11px;color:{remote_color};margin:3px 0 0;font-weight:600;">
                    {int(remote_pct)}%</p>
            </div>
        </div>
    </div>"""


def section_header(title: str, subtitle: str = "") -> str:
    """Styled section header HTML."""
    sub = (
        f'<p style="font-size:13px;color:{TEXT_MUTED};margin:3px 0 0;'
        f'font-family:Inter,sans-serif;">{subtitle}</p>'
        if subtitle else ""
    )
    return f"""
    <div style="margin:8px 0 16px;">
        <p style="font-size:13px;font-weight:600;letter-spacing:0.06em;
                  text-transform:uppercase;color:{TEXT_MUTED};margin:0;
                  font-family:Inter,sans-serif;">{title}</p>
        {sub}
    </div>"""


# ── CHART_CONFIG + apply_theme (spec-compatible names) ────────────────────────
CHART_CONFIG = {
    "paper_bgcolor": "rgba(0,0,0,0)",
    "plot_bgcolor":  "rgba(0,0,0,0)",
    "font": {
        "color":  TEXT_SECONDARY,
        "family": "Inter, -apple-system, sans-serif",
    },
    "margin": {"t": 40, "b": 40, "l": 40, "r": 40},
    "colorway": [INDIGO, GREEN, AMBER, ROSE, PURPLE, CYAN, "#fb923c", "#e879f9"],
    "xaxis": {
        "gridcolor": BORDER,
        "linecolor": BORDER_ACT,
        "tickcolor": TEXT_MUTED,
        "tickfont":  {"color": TEXT_MUTED},
    },
    "yaxis": {
        "gridcolor": BORDER,
        "linecolor": BORDER_ACT,
        "tickcolor": TEXT_MUTED,
        "tickfont":  {"color": TEXT_MUTED},
    },
}


def apply_theme(fig: go.Figure, title: str = "", height: int = 340) -> go.Figure:
    """Alias for apply() — stamps dark theme onto any Plotly figure.

    Exposed as apply_theme so page code can `from jobeai.dashboard.theme import apply_theme`.
    """
    return apply(fig, title=title, height=height)


def page_header(title: str, subtitle: str = "", badge: str = "") -> None:
    """Full-width page header — renders directly via st.markdown()."""
    import streamlit as _st
    icon_html = (
        f'<span style="font-size:26px;margin-right:8px;line-height:1;">{badge}</span>'
        if badge else ""
    )
    sub_html = (
        f'<p style="font-size:14px;color:{TEXT_MUTED};margin:0;'
        f'line-height:1.6;max-width:640px;font-family:Inter,sans-serif;">{subtitle}</p>'
        if subtitle else ""
    )
    _st.markdown(
        f'<div style="padding:20px 0 16px;">'
        f'<div style="display:flex;align-items:center;gap:2px;margin-bottom:6px;">'
        f'{icon_html}'
        f'<h1 style="font-size:26px;font-weight:800;color:{TEXT_PRIMARY};'
        f'letter-spacing:-0.5px;margin:0;font-family:Inter,-apple-system,sans-serif;">'
        f'{title}</h1>'
        f'</div>'
        f'{sub_html}'
        f'<div style="height:1px;background:{BORDER};margin-top:14px;"></div>'
        f'</div>',
        unsafe_allow_html=True,
    )


# ── 2026 Design Refresh ───────────────────────────────────────────────────────
# New primitives used by redesigned pages.  Old constants kept for compatibility.

COLORS: dict[str, str] = {
    "bg_base":       "#060910",
    "bg_surface":    "#0d1117",
    "bg_elevated":   "#161b22",
    "bg_hover":      "#1c2128",
    "border":        "#21262d",
    "border_accent": "#30363d",
    "indigo":        "#6366f1",
    "indigo_dim":    "#312e81",
    "indigo_glow":   "rgba(99,102,241,0.15)",
    "green":         "#10b981",
    "amber":         "#f59e0b",
    "red":           "#ef4444",
    "cyan":          "#06b6d4",
    "text_primary":  "#e6edf3",
    "text_secondary":"#8b949e",
    "text_muted":    "#484f58",
}

# Inject these CSS classes once at startup via app.py
DESIGN_CSS = """<style>
.live-dot {
    width:8px;height:8px;background:#10b981;
    border-radius:50%;display:inline-block;
    animation:pulse-g 2s infinite;
}
@keyframes pulse-g {
    0%,100%{opacity:1;box-shadow:0 0 0 0 rgba(16,185,129,.4);}
    50%{opacity:.8;box-shadow:0 0 0 6px rgba(16,185,129,0);}
}
.stat-badge{
    display:inline-flex;align-items:center;gap:6px;
    background:#161b22;border:1px solid #21262d;
    border-radius:6px;padding:6px 12px;
    font-size:12px;color:#8b949e;
}
.stat-badge .value{color:#e6edf3;font-weight:600;}
.jb-skill-pill{
    display:inline-block;
    background:rgba(99,102,241,.1);
    border:1px solid rgba(99,102,241,.25);
    color:#a5b4fc;border-radius:999px;
    padding:2px 9px;font-size:11px;font-weight:500;margin:2px;
}
.jb-apply-btn{
    display:inline-flex;align-items:center;gap:5px;
    padding:5px 12px;
    background:rgba(99,102,241,.1);
    border:1px solid rgba(99,102,241,.3);
    border-radius:6px;color:#a5b4fc;
    font-size:11px;font-weight:500;
    text-decoration:none;
}
.jb-apply-btn:hover{
    background:rgba(99,102,241,.2);
    border-color:rgba(99,102,241,.5);color:#c7d2fe;
}
</style>"""


def chart(
    fig: go.Figure,
    title: str | None = None,
    height: int = 380,
    subtitle: str | None = None,
    source: str | None = None,
) -> go.Figure:
    """Apply JobeAI premium theme to any Plotly figure.

    Parameters
    ----------
    title    : bold headline rendered above the chart
    height   : pixel height (small=250, standard=380, large=500)
    subtitle : muted sub-headline rendered below title
    source   : data-source note shown at bottom-left
    """
    title_text: str | None = None
    if title:
        if subtitle:
            title_text = (
                f"<b style='color:#e6edf3;font-size:15px'>{title}</b>"
                f"<br><sup style='color:#8b949e;font-size:11px'>{subtitle}</sup>"
            )
        else:
            title_text = f"<b style='color:#e6edf3;font-size:15px'>{title}</b>"

    annotations: list[dict] = []
    if source:
        annotations.append(dict(
            text=f"Source: {source}",
            xref="paper", yref="paper",
            x=0, y=-0.14,
            showarrow=False,
            font=dict(size=10, color="#484f58"),
            xanchor="left",
        ))

    layout: dict = dict(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(
            family="-apple-system,BlinkMacSystemFont,'Segoe UI',system-ui,sans-serif",
            color="#8b949e",
            size=12,
        ),
        height=height,
        margin=dict(
            t=72 if title else 24,
            b=52 if source else 24,
            l=16, r=16,
        ),
        xaxis=dict(
            gridcolor="#1c2128",
            linecolor="#30363d",
            tickcolor="#484f58",
            tickfont=dict(color="#8b949e", size=11),
            showgrid=True,
            zeroline=False,
            zerolinecolor="#30363d",
            showspikes=False,
        ),
        yaxis=dict(
            gridcolor="#1c2128",
            linecolor="#30363d",
            tickcolor="#484f58",
            tickfont=dict(color="#8b949e", size=11),
            showgrid=True,
            zeroline=False,
            zerolinecolor="#30363d",
        ),
        colorway=[
            "#6366f1", "#10b981", "#f59e0b",
            "#8b5cf6", "#06b6d4", "#f97316",
            "#ec4899", "#84cc16",
        ],
        showlegend=True,
        legend=dict(
            bgcolor="rgba(13,17,23,0.8)",
            bordercolor="#21262d",
            borderwidth=1,
            font=dict(color="#8b949e", size=11),
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="right",
            x=1,
        ),
        hoverlabel=dict(
            bgcolor="#161b22",
            bordercolor="#30363d",
            font=dict(color="#e6edf3", size=12),
        ),
        hovermode="closest",
        annotations=annotations,
    )

    if title_text:
        layout["title"] = dict(
            text=title_text,
            font=dict(size=15, color="#e6edf3"),
            x=0, xanchor="left",
            xref="paper",
        )

    fig.update_layout(**layout)
    return fig


# ── Chart helpers ──────────────────────────────────────────────────────────────

COMPANY_COLORS = [
    "#6366f1", "#10b981", "#f59e0b",
    "#ef4444", "#8b5cf6", "#06b6d4",
    "#f97316", "#ec4899",
]


def company_color(name: str) -> str:
    """Deterministic color for a company name."""
    if not name:
        return COMPANY_COLORS[0]
    return COMPANY_COLORS[ord(name[0].upper()) % len(COMPANY_COLORS)]


def add_benchmark_line(
    fig: go.Figure,
    value: float,
    label: str,
    color: str = "#f59e0b",
    axis: str = "y",
) -> go.Figure:
    """Add a dotted reference line with annotation to a chart."""
    if axis == "y":
        fig.add_hline(
            y=value,
            line_dash="dot",
            line_color=color,
            line_width=1.5,
            annotation_text=f"  {label}",
            annotation_position="top right",
            annotation_font=dict(color=color, size=10),
            annotation_bgcolor="rgba(13,17,23,0.75)",
        )
    else:
        fig.add_vline(
            x=value,
            line_dash="dot",
            line_color=color,
            line_width=1.5,
            annotation_text=f"  {label}",
            annotation_position="top right",
            annotation_font=dict(color=color, size=10),
            annotation_bgcolor="rgba(13,17,23,0.75)",
        )
    return fig


def add_quadrant_labels(
    fig: go.Figure,
    x_mid: float,
    y_mid: float,
) -> go.Figure:
    """Overlay four quadrant labels on a scatter chart."""
    labels = [
        (x_mid * 1.6,  y_mid * 1.08, "🏆 Priority skills",  "#10b981"),
        (x_mid * 0.25, y_mid * 1.08, "💰 High pay, niche",  "#f59e0b"),
        (x_mid * 1.6,  y_mid * 0.92, "📈 Common baseline",  "#8b949e"),
        (x_mid * 0.25, y_mid * 0.92, "⚠️ Low priority",    "#ef4444"),
    ]
    for x, y, text, color in labels:
        fig.add_annotation(
            x=x, y=y,
            text=text,
            showarrow=False,
            font=dict(color=color, size=11, family="system-ui"),
            bgcolor="rgba(13,17,23,0.75)",
            bordercolor=color,
            borderwidth=1,
            borderpad=4,
        )
    return fig


def metric_card(label: str, value: str, delta: str,
                delta_type: str = "neutral") -> str:
    """Premium HTML metric card — label / big number / delta line."""
    color = {"positive": "#10b981", "neutral": "#8b949e",
             "negative": "#ef4444"}.get(delta_type, "#8b949e")
    return (
        f'<div style="background:#0d1117;border:1px solid #21262d;'
        f'border-radius:12px;padding:20px 24px;height:100%;">'
        f'<div style="font-size:12px;color:#8b949e;margin-bottom:6px;'
        f'font-weight:500;">{label}</div>'
        f'<div style="font-size:32px;font-weight:700;color:#e6edf3;'
        f'letter-spacing:-1px;line-height:1;">{value}</div>'
        f'<div style="font-size:12px;margin-top:6px;font-weight:500;'
        f'color:{color};">{delta}</div>'
        f'</div>'
    )


def insight_box_html(text: str, label: str = "Key insight") -> str:
    """Indigo left-bordered insight callout."""
    return (
        f'<div style="background:rgba(99,102,241,.08);'
        f'border:1px solid rgba(99,102,241,.2);'
        f'border-left:3px solid #6366f1;border-radius:8px;'
        f'padding:14px 18px;margin:24px 0;">'
        f'<div style="font-size:11px;font-weight:600;color:#6366f1;'
        f'letter-spacing:.05em;text-transform:uppercase;margin-bottom:6px;">'
        f'💡 {label}</div>'
        f'<div style="font-size:14px;color:#c9d1d9;line-height:1.6;">{text}</div>'
        f'</div>'
    )


def skill_row_html(rank: int, skill: str, pct: float, count: int) -> str:
    """One row of the skill demand leaderboard with animated progress bar."""
    max_pct = 25.0  # assume top skill ≤ 25% so bar fills cleanly
    bar_w   = min(int(pct / max_pct * 100), 100)
    return (
        f'<div style="display:flex;align-items:center;gap:12px;padding:9px 0;'
        f'border-bottom:1px solid #21262d;">'
        f'<span style="font-size:11px;color:#484f58;width:20px;text-align:right;'
        f'flex-shrink:0;">{rank}</span>'
        f'<span style="font-size:14px;color:#e6edf3;flex:1;font-weight:500;'
        f'overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">{skill}</span>'
        f'<div style="width:120px;flex-shrink:0;">'
        f'<div style="background:#21262d;border-radius:999px;height:6px;overflow:hidden;">'
        f'<div style="height:100%;border-radius:999px;width:{bar_w}%;'
        f'background:linear-gradient(90deg,#6366f1,#8b5cf6);"></div>'
        f'</div></div>'
        f'<span style="font-size:12px;color:#6366f1;font-weight:600;'
        f'width:36px;text-align:right;flex-shrink:0;">{int(pct)}%</span>'
        f'</div>'
    )


def company_circle_html(company: str, size: int = 36) -> str:
    """Colored rounded square with company initial — for job and company cards."""
    initial = company[0].upper() if company else "?"
    color   = PALETTE[abs(hash(company)) % len(PALETTE)]
    r       = max(size // 4, 6)
    return (
        f'<div style="width:{size}px;height:{size}px;border-radius:{r}px;flex-shrink:0;'
        f'background:{color}20;border:1px solid {color}40;'
        f'display:flex;align-items:center;justify-content:center;'
        f'font-size:{size // 3}px;font-weight:800;color:{color};">{initial}</div>'
    )
