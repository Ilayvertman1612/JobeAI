"""
JobeAI Visual System — single source of truth.

Financial Editorial palette (warm parchment, FT red signal).
Every chart, card, and badge imports from here — never invent ad-hoc colors
in page files.
"""

from pathlib import Path

import plotly.graph_objects as go

# ── Color System — Financial Editorial ────────────────────────────────────────
# Warm parchment base — Bloomberg meets Financial Times
BG          = "#F7F5F0"    # warm parchment base
SURFACE     = "#F0ECE4"    # raised surface
CARD        = "#FFFFFF"    # pure white cards
CARD_HOVER  = "#FAF8F4"    # very subtle hover
BORDER      = "#E7E3DC"    # warm grey border
BORDER_ACT  = "#D5CFC5"    # emphasized border (alias: BORDER_STR)
BORDER_STR  = "#D5CFC5"    # emphasized border

# Ink scale (not pure black — parchment-aware)
INK         = "#1C1917"    # deepest ink
INK_2       = "#57534E"    # secondary ink
INK_3       = "#78716C"    # muted ink
INK_4       = "#A8A29E"    # very muted

# Legacy typography aliases (kept for backward compatibility)
TEXT_PRIMARY   = "#1C1917"   # → INK
TEXT_SECONDARY = "#57534E"   # → INK_2
TEXT_MUTED     = "#A8A29E"   # → INK_4

# Signal colors
SIGNAL       = "#C8102E"                     # FT red — primary accent
SIGNAL_SOFT  = "rgba(200,16,46,0.08)"        # soft red tint
GROWTH       = "#1D6B48"                     # forest green — salary / up
GROWTH_SOFT  = "rgba(29,107,72,0.10)"        # soft green tint
AMBER        = "#B45309"                     # deep amber — warning / trend
AMBER_SOFT   = "rgba(180,83,9,0.10)"         # soft amber tint
LINK         = "#1E40AF"                     # deep blue — links / info
LINK_SOFT    = "rgba(30,64,175,0.10)"        # soft blue tint
VIOLET       = "#6D28D9"                     # deep violet — secondary
VIOLET_SOFT  = "rgba(109,40,217,0.10)"       # soft violet tint
OCEAN        = "#0C7AB0"                     # ocean blue — data
OCEAN_SOFT   = "rgba(12,122,176,0.10)"       # soft ocean tint

# Legacy signal aliases (kept for backward compatibility)
INDIGO       = "#1E40AF"                     # → LINK
INDIGO_SOFT  = "rgba(30,64,175,0.10)"        # → LINK_SOFT
GREEN        = "#1D6B48"                     # → GROWTH
GREEN_SOFT   = "rgba(29,107,72,0.10)"        # → GROWTH_SOFT
ROSE         = "#C8102E"                     # → SIGNAL
ROSE_SOFT    = "rgba(200,16,46,0.08)"        # → SIGNAL_SOFT
CYAN         = "#0C7AB0"                     # → OCEAN
CYAN_SOFT    = "rgba(12,122,176,0.10)"       # → OCEAN_SOFT
PURPLE       = "#6D28D9"                     # → VIOLET
PURPLE_SOFT  = "rgba(109,40,217,0.10)"       # → VIOLET_SOFT

# Sequential palette for multi-series charts (Financial Editorial)
PALETTE = [SIGNAL, LINK, GROWTH, AMBER, VIOLET, OCEAN, "#92400E", "#5B21B6"]

# ── Typography (match Google Fonts stack) ───────────────────────────────────
FONT_DISPLAY = "Playfair Display, Georgia, serif"
FONT_MONO = "DM Mono, monospace"
FONT_BODY = "Outfit, system-ui, sans-serif"


def company_color(name: str) -> str:
    """Return a deterministic palette color for a company name."""
    return PALETTE[hash(name) % len(PALETTE)]


def add_benchmark_line(
    fig: go.Figure,
    value: float,
    label: str,
    color: str = AMBER,
    axis: str = "x",
) -> None:
    """Add a dashed reference line (vertical on x-axis, horizontal on y-axis)."""
    if axis == "x":
        fig.add_vline(
            x=value,
            line_dash="dot",
            line_color=color,
            line_width=1,
            annotation_text=label,
            annotation_position="top right",
            annotation_font=dict(color=color, size=10),
        )
    else:
        fig.add_hline(
            y=value,
            line_dash="dot",
            line_color=color,
            line_width=1,
            annotation_text=label,
            annotation_position="right",
            annotation_font=dict(color=color, size=10),
        )


def add_quadrant_labels(
    fig: go.Figure,
    x_mid: float,
    y_mid: float,
) -> None:
    """Add corner labels to a 2×2 quadrant scatter chart."""
    labels = [
        (x_mid * 1.6, y_mid * 1.12, "Priority",       "#1D6B48"),
        (x_mid * 0.3, y_mid * 1.12, "High-pay niche",  "#B45309"),
        (x_mid * 1.6, y_mid * 0.88, "Common baseline", "#1E40AF"),
        (x_mid * 0.3, y_mid * 0.88, "Lower priority",  "#A8A29E"),
    ]
    for x, y, text, color in labels:
        fig.add_annotation(
            x=x, y=y,
            text=text,
            showarrow=False,
            font=dict(color=color, size=10),
            bgcolor="rgba(255,255,255,0.92)",
            borderpad=3,
        )

ROLE_COLORS = {
    "software_engineering": INDIGO,
    "data":                 CYAN,
    "devops":               AMBER,
    "ai_ml":                PURPLE,
    "product":              GREEN,
    "design":               ROSE,
    "security":             "#EA580C",
    "other":                TEXT_MUTED,
    "unclassified":         TEXT_MUTED,
}

# ── Plotly Base Layout ─────────────────────────────────────────────────────────
_BASE = dict(
    paper_bgcolor="rgba(0,0,0,0)",   # fully transparent — page BG shows through
    plot_bgcolor="rgba(0,0,0,0)",    # fully transparent — eliminates white-box bug
    font=dict(family="Outfit, sans-serif", color=TEXT_SECONDARY, size=12),
    margin=dict(l=12, r=12, t=36, b=12),
    showlegend=False,
    hoverlabel=dict(
        bgcolor="#FFFFFF",
        bordercolor=BORDER,
        font_color=TEXT_PRIMARY,
        font_size=13,
    ),
    colorway=["#1E40AF","#1D6B48","#B45309","#6D28D9","#0C7AB0","#EA580C","#C8102E","#4D7C0F"],
    xaxis=dict(gridcolor=BORDER, linecolor=BORDER_ACT, zerolinecolor=BORDER,
               tickfont=dict(color=TEXT_MUTED), zeroline=False),
    yaxis=dict(gridcolor=BORDER, linecolor=BORDER_ACT, zerolinecolor=BORDER,
               tickfont=dict(color=TEXT_MUTED), zeroline=False),
)


def apply(fig: go.Figure, title: str = "", height: int = 340) -> go.Figure:
    """Stamp the base light theme onto any figure."""
    layout = {**_BASE, "height": height}
    if title:
        layout["title"] = dict(
            text=title,
            font=dict(color=TEXT_SECONDARY, size=12, family="Outfit, sans-serif"),
            x=0, xanchor="left", y=0.98,
        )
    fig.update_layout(**layout)
    return fig


# ── Chart Builders ─────────────────────────────────────────────────────────────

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


# ── HTML Component Builders ────────────────────────────────────────────────────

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
        f'font-family:Outfit,sans-serif;">{subtitle}</p>'
        if subtitle else ""
    )
    return f"""
    <div style="margin:8px 0 16px;">
        <p style="font-size:13px;font-weight:600;letter-spacing:0.06em;
                  text-transform:uppercase;color:{TEXT_MUTED};margin:0;
                  font-family:Outfit,sans-serif;">{title}</p>
        {sub}
    </div>"""


def page_header(title: str, subtitle: str = "", emoji: str = "") -> None:
    """Full-width page header — Financial Editorial style. Renders via st.markdown()."""
    import streamlit as _st

    icon_html = (
        f'<span style="font-size:26px;line-height:1;margin-right:10px;'
        f'display:inline-block;vertical-align:middle;">{emoji}</span>'
        if emoji else ""
    )
    subtitle_html = (
        f'<p style="font-family:Outfit,sans-serif;font-size:15px;font-weight:400;'
        f'color:#78716C;margin:8px 0 0;line-height:1.6;max-width:680px;'
        f'display:block;visibility:visible;opacity:1;">{subtitle}</p>'
        if subtitle else ""
    )
    _st.markdown(
        f'<div style="padding:28px 0 20px;margin-bottom:8px;display:block;'
        f'visibility:visible;overflow:visible;width:100%;">'
        f'<div style="display:flex;align-items:center;flex-wrap:nowrap;gap:2px;'
        f'margin-bottom:4px;overflow:visible;">'
        f'{icon_html}'
        f'<h1 style="font-family:\'Playfair Display\',Georgia,serif;font-size:34px;font-weight:700;'
        f'color:#1C1917;letter-spacing:-0.5px;margin:0;padding:0;line-height:1.15;'
        f'display:block;visibility:visible;">{title}</h1>'
        f'</div>'
        f'{subtitle_html}'
        f'<div style="margin-top:16px;display:flex;align-items:center;gap:0;width:100%;">'
        f'<div style="height:3px;width:48px;background:#C8102E;border-radius:1px;flex-shrink:0;"></div>'
        f'<div style="height:1px;flex:1;background:#E7E3DC;"></div>'
        f'</div>'
        f'</div>',
        unsafe_allow_html=True,
    )


# ── 2026 Design Refresh ───────────────────────────────────────────────────────
# New primitives used by redesigned pages.  Old constants kept for compatibility.

COLORS: dict[str, str] = {
    "bg_base":       "#F7F5F0",
    "bg_surface":    "#F0ECE4",
    "bg_elevated":   "#FFFFFF",
    "bg_hover":      "#FAF8F4",
    "border":        "#E7E3DC",
    "border_accent": "#D5CFC5",
    "signal":        "#C8102E",
    "signal_dim":    "rgba(200,16,46,0.10)",
    "signal_glow":   "rgba(200,16,46,0.08)",
    "growth":        "#1D6B48",
    "amber":         "#B45309",
    "link":          "#1E40AF",
    "ocean":         "#0C7AB0",
    "text_primary":  "#1C1917",
    "text_secondary":"#57534E",
    "text_muted":    "#A8A29E",
}

# Inject these CSS classes once at startup via app.py
DESIGN_CSS = """<style>
.live-dot {
    width:8px;height:8px;background:#1D6B48;
    border-radius:50%;display:inline-block;
    animation:pulse-g 2s infinite;
}
@keyframes pulse-g {
    0%,100%{opacity:1;box-shadow:0 0 0 0 rgba(29,107,72,.4);}
    50%{opacity:.8;box-shadow:0 0 0 6px rgba(29,107,72,0);}
}
.stat-badge{
    display:inline-flex;align-items:center;gap:6px;
    background:#F0ECE4;border:1px solid #E7E3DC;
    border-radius:4px;padding:6px 12px;
    font-size:12px;font-family:'Outfit',sans-serif;color:#78716C;
}
.stat-badge .value{color:#1C1917;font-weight:600;font-family:'DM Mono',monospace;}
.jb-skill-pill{
    display:inline-block;
    background:rgba(200,16,46,0.07);
    border:1px solid rgba(200,16,46,0.18);
    color:#C8102E;border-radius:2px;
    padding:2px 9px;font-size:11px;font-weight:400;margin:2px;
    font-family:'DM Mono',monospace;
}
.jb-apply-btn{
    display:inline-flex;align-items:center;gap:5px;
    padding:5px 12px;
    background:rgba(200,16,46,0.05);
    border:1px solid rgba(200,16,46,0.20);
    border-radius:4px;color:#C8102E;
    font-size:11px;font-weight:600;
    font-family:'Outfit',sans-serif;
    text-decoration:none;
}
.jb-apply-btn:hover{
    background:rgba(200,16,46,0.12);
    border-color:#C8102E;color:#A50D26;
}
</style>"""

# ── Component CSS (injected once at startup via app.py) ───────────────────────
COMPONENT_CSS = """<style>
/* ── Fonts (Playfair Display + DM Mono + Outfit) ─────── */
@import url('https://fonts.googleapis.com/css2?family=Playfair+Display:wght@700;800&family=DM+Mono:wght@400;500&family=Outfit:wght@300;400;500;600&display=swap');
/* ── Component 1: Hero ── */
.jb-hero{position:relative;background:#F7F5F0;border:1px solid #E7E3DC;border-radius:16px;padding:44px 40px 40px;overflow:hidden;isolation:isolate;font-family:'Outfit',sans-serif;}
.jb-hero::before{content:'';position:absolute;inset:0;background-image:linear-gradient(rgba(30,64,175,0.04) 1px,transparent 1px),linear-gradient(90deg,rgba(30,64,175,0.04) 1px,transparent 1px);background-size:48px 48px;pointer-events:none;z-index:0;}
.jb-glow{position:absolute;top:-120px;left:50%;transform:translateX(-50%);width:700px;height:260px;background:radial-gradient(ellipse at center,rgba(30,64,175,0.13) 0%,transparent 68%);pointer-events:none;z-index:0;}
.jb-corner-tl,.jb-corner-br{position:absolute;width:32px;height:32px;pointer-events:none;z-index:1;}
.jb-corner-tl{top:12px;left:12px;border-top:1.5px solid rgba(30,64,175,0.35);border-left:1.5px solid rgba(30,64,175,0.35);border-radius:4px 0 0 0;}
.jb-corner-br{bottom:12px;right:12px;border-bottom:1.5px solid rgba(30,64,175,0.35);border-right:1.5px solid rgba(30,64,175,0.35);border-radius:0 0 4px 0;}
.jb-inner{position:relative;z-index:2;}
.jb-status{display:flex;align-items:center;gap:10px;margin-bottom:36px;}
.jb-pulse{position:relative;width:8px;height:8px;flex-shrink:0;}
.jb-pulse-dot{width:8px;height:8px;background:#1D6B48;border-radius:50%;position:absolute;}
.jb-pulse-ring{width:8px;height:8px;border-radius:50%;background:rgba(29,107,72,0.4);position:absolute;animation:jb-ping 2s ease-out infinite;}
@keyframes jb-ping{0%{transform:scale(1);opacity:0.8;}80%,100%{transform:scale(2.5);opacity:0;}}
.jb-status-label{font-family:'DM Mono',monospace;font-size:11px;font-weight:500;color:#1D6B48;letter-spacing:0.14em;text-transform:uppercase;}
.jb-status-sep{width:1px;height:14px;background:#E7E3DC;}
.jb-status-meta{font-family:'DM Mono',monospace;font-size:11px;color:#A8A29E;letter-spacing:0.06em;}
.jb-ai-badge{display:inline-flex;align-items:center;gap:5px;font-family:'DM Mono',monospace;font-size:10px;font-weight:600;letter-spacing:0.1em;text-transform:uppercase;color:#4F78D4;background:rgba(30,64,175,0.06);border:1px solid rgba(30,64,175,0.22);border-radius:5px;padding:3px 9px;}
.jb-ai-badge-dot{width:5px;height:5px;background:#1E40AF;border-radius:50%;}
.jb-number-row{display:flex;align-items:baseline;margin-bottom:8px;line-height:1;}
.jb-number{font-family:'DM Mono',monospace;font-size:88px;font-weight:700;color:#1C1917;letter-spacing:-0.04em;font-variant-numeric:tabular-nums;line-height:0.95;}
.jb-number-comma{color:#D5CFC5;font-family:'DM Mono',monospace;font-size:88px;font-weight:700;letter-spacing:-0.04em;line-height:0.95;}
.jb-subhead{font-size:17px;font-weight:400;color:#A8A29E;letter-spacing:-0.01em;margin-bottom:40px;line-height:1.55;}
.jb-subhead strong{color:#78716C;font-weight:500;}
.jb-stats{display:grid;grid-template-columns:1fr 1fr 1fr;gap:0;border:1px solid #E7E3DC;border-radius:12px;overflow:hidden;margin-bottom:16px;background:#F0ECE4;}
.jb-stat{padding:22px 24px;border-right:1px solid #E7E3DC;position:relative;transition:background 0.15s;cursor:default;}
.jb-stat:last-child{border-right:none;}
.jb-stat:hover{background:#FFFFFF;}
.jb-stat::before{content:'';position:absolute;top:0;left:0;right:0;height:2px;opacity:0;transition:opacity 0.2s;}
.jb-stat:hover::before{opacity:1;}
.jb-stat-accent-indigo::before{background:linear-gradient(90deg,transparent,#1E40AF,transparent);}
.jb-stat-accent-green::before{background:linear-gradient(90deg,transparent,#1D6B48,transparent);}
.jb-stat-accent-amber::before{background:linear-gradient(90deg,transparent,#B45309,transparent);}
.jb-stat-key{font-family:'DM Mono',monospace;font-size:9.5px;font-weight:500;letter-spacing:0.14em;text-transform:uppercase;color:#A8A29E;margin-bottom:10px;}
.jb-stat-val{font-family:'DM Mono',monospace;font-size:30px;font-weight:700;font-variant-numeric:tabular-nums;letter-spacing:-0.025em;line-height:1;margin-bottom:5px;}
.jb-stat-desc{font-size:12px;color:#A8A29E;margin-bottom:10px;line-height:1.4;}
.jb-tag{display:inline-flex;align-items:center;gap:4px;font-family:'DM Mono',monospace;font-size:10px;font-weight:600;letter-spacing:0.06em;padding:3px 8px;border-radius:4px;}
.jb-tag-green{background:rgba(29,107,72,0.08);color:#1D6B48;border:1px solid rgba(29,107,72,0.18);}
.jb-tag-amber{background:rgba(180,83,9,0.08);color:#B45309;border:1px solid rgba(180,83,9,0.18);}
.jb-tag-indigo{background:rgba(30,64,175,0.08);color:#4F78D4;border:1px solid rgba(30,64,175,0.18);}
.jb-ticker{display:flex;align-items:center;border:1px solid #E7E3DC;border-radius:8px;overflow:hidden;margin-bottom:28px;background:#FAF8F4;}
.jb-ticker-label{font-family:'DM Mono',monospace;font-size:9px;font-weight:600;letter-spacing:0.16em;text-transform:uppercase;color:#1E40AF;background:rgba(30,64,175,0.06);border-right:1px solid #E7E3DC;padding:9px 14px;white-space:nowrap;flex-shrink:0;}
.jb-ticker-items{display:flex;align-items:center;overflow:hidden;flex:1;}
.jb-ticker-item{display:flex;align-items:center;gap:8px;padding:9px 18px;border-right:1px solid #E7E3DC;white-space:nowrap;}
.jb-ticker-item:last-child{border-right:none;}
.jb-ticker-name{font-family:'DM Mono',monospace;font-size:12px;font-weight:600;color:#1C1917;}
.jb-ticker-pct{font-family:'DM Mono',monospace;font-size:12px;color:#1E40AF;font-weight:500;}
.jb-ticker-bar{width:48px;height:3px;background:#E7E3DC;border-radius:2px;overflow:hidden;}
.jb-ticker-fill{height:100%;border-radius:2px;background:linear-gradient(90deg,#1D4ED8,#4F78D4);}
.jb-cta-row{display:flex;align-items:center;gap:12px;flex-wrap:wrap;}
.jb-btn-primary{display:inline-flex;align-items:center;gap:8px;background:#1C1917;color:#F7F5F0;font-family:'Outfit',sans-serif;font-size:14px;font-weight:600;padding:13px 26px;border-radius:4px;border:1px solid #1C1917;cursor:pointer;letter-spacing:0.02em;transition:all 0.15s;white-space:nowrap;text-decoration:none;}
.jb-btn-primary:hover{background:#57534E;border-color:#57534E;color:#F7F5F0;}
.jb-btn-ghost{display:inline-flex;align-items:center;gap:6px;color:#1C1917;font-family:'Outfit',sans-serif;font-size:13px;font-weight:600;padding:13px 20px;border-radius:4px;border:1px solid #D5CFC5;background:#F7F5F0;cursor:pointer;white-space:nowrap;transition:all 0.15s;text-decoration:none;letter-spacing:0.02em;}
.jb-btn-ghost:hover{color:#F7F5F0;background:#1C1917;border-color:#1C1917;}
.jb-cta-note{font-family:'DM Mono',monospace;font-size:11px;color:#D5CFC5;letter-spacing:0.04em;margin-left:4px;}

/* ── Component 2: Job Card ── */
.jb2-card{position:relative;background:#F7F5F0;border:1px solid #E7E3DC;border-radius:12px;padding:0;margin-bottom:10px;overflow:hidden;transition:border-color .18s,background .18s,transform .18s,box-shadow .18s;cursor:pointer;font-family:'Outfit',sans-serif;}
.jb2-card:hover{border-color:#D5CFC5;background:#F0ECE4;transform:translateY(-1px);box-shadow:0 4px 12px rgba(0,0,0,.06);}
.jb2-accent{position:absolute;left:0;top:0;bottom:0;width:3px;border-radius:12px 0 0 12px;opacity:0;transition:opacity .2s;}
.jb2-card:hover .jb2-accent{opacity:1;}
.jb2-new{position:absolute;top:14px;right:14px;font-family:'DM Mono',monospace;font-size:9px;font-weight:700;letter-spacing:.12em;text-transform:uppercase;color:#1D6B48;background:rgba(16,185,129,.1);border:1px solid rgba(16,185,129,.2);border-radius:4px;padding:2px 7px;}
.jb2-body{display:flex;align-items:flex-start;gap:16px;padding:20px 20px 0 22px;}
.jb2-circle{width:42px;height:42px;border-radius:10px;display:flex;align-items:center;justify-content:center;font-family:'DM Mono',monospace;font-size:16px;font-weight:700;color:#fff;flex-shrink:0;}
.jb2-content{flex:1;min-width:0;}
.jb2-title{font-size:15px;font-weight:600;color:#1C1917;letter-spacing:-.01em;line-height:1.3;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;margin-bottom:4px;padding-right:72px;}
.jb2-company{font-size:13px;font-weight:500;color:#1E40AF;letter-spacing:-.01em;margin-bottom:10px;}
.jb2-meta{display:flex;align-items:center;flex-wrap:wrap;gap:0;margin-bottom:14px;}
.jb2-meta-item{display:flex;align-items:center;gap:5px;font-family:'DM Mono',monospace;font-size:11px;color:#A8A29E;white-space:nowrap;}
.jb2-sep{width:3px;height:3px;background:#E7E3DC;border-radius:50%;margin:0 10px;flex-shrink:0;}
.jb2-salary{font-family:'DM Mono',monospace;font-size:12px;font-weight:600;color:#1D6B48;}
.jb2-salary-na{font-family:'DM Mono',monospace;font-size:11px;color:#D5CFC5;}
.jb2-skills{display:flex;align-items:center;flex-wrap:wrap;gap:6px;padding:0 22px 16px;}
.jb2-skill{font-family:'DM Mono',monospace;font-size:10px;font-weight:500;letter-spacing:.04em;color:#78716C;background:rgba(255,255,255,.03);border:1px solid #E7E3DC;border-radius:5px;padding:3px 9px;transition:color .15s,border-color .15s,background .15s;white-space:nowrap;}
.jb2-card:hover .jb2-skill{border-color:rgba(30,64,175,.18);color:#1E40AF;background:rgba(30,64,175,.05);}
.jb2-skill-more{font-family:'DM Mono',monospace;font-size:10px;color:#A8A29E;padding:3px 6px;white-space:nowrap;}
.jb2-no-skills{font-family:'DM Mono',monospace;font-size:10px;color:#D5CFC5;padding:0 22px 16px;letter-spacing:.06em;}
.jb2-footer{display:flex;align-items:center;justify-content:space-between;padding:10px 20px 14px 22px;border-top:1px solid #F0ECE4;}
.jb2-date{font-family:'DM Mono',monospace;font-size:10px;color:#D5CFC5;letter-spacing:.06em;}
.jb2-actions{display:flex;align-items:center;gap:8px;}
.jb2-btn-apply{display:inline-flex;align-items:center;gap:6px;font-family:'Outfit',sans-serif;font-size:12px;font-weight:600;color:#1C1917;background:#F7F5F0;border:1px solid #D5CFC5;border-radius:4px;padding:6px 14px;cursor:pointer;text-decoration:none;transition:all .15s;letter-spacing:0.02em;}
.jb2-btn-apply:hover{background:#1C1917;border-color:#1C1917;color:#F7F5F0;}
.jb2-badge{font-family:'DM Mono',monospace;font-size:10px;font-weight:600;letter-spacing:.08em;text-transform:uppercase;padding:2px 7px;border-radius:4px;white-space:nowrap;}
.jb2-sen-junior{color:#0C7AB0;background:rgba(6,182,212,.08);border:1px solid rgba(6,182,212,.2);}
.jb2-sen-mid{color:#1E40AF;background:rgba(30,64,175,.08);border:1px solid rgba(30,64,175,.2);}
.jb2-sen-senior{color:#1D6B48;background:rgba(16,185,129,.08);border:1px solid rgba(16,185,129,.2);}
.jb2-sen-lead{color:#B45309;background:rgba(245,158,11,.08);border:1px solid rgba(245,158,11,.2);}
.jb2-sen-staff{color:#6D28D9;background:rgba(168,85,247,.08);border:1px solid rgba(168,85,247,.2);}
.jb2-sen-intern{color:#78716C;background:rgba(120,113,108,.08);border:1px solid rgba(120,113,108,.2);}
.jb2-remote-yes{color:#1D6B48;background:rgba(16,185,129,.08);border:1px solid rgba(16,185,129,.15);}
.jb2-remote-hybrid{color:#B45309;background:rgba(245,158,11,.08);border:1px solid rgba(245,158,11,.15);}
.jb2-remote-onsite{color:#C8102E;background:rgba(244,63,94,.08);border:1px solid rgba(244,63,94,.15);}

/* ── Component 3: Skill Leaderboard ── */
.jb3-wrap{font-family:'Outfit',sans-serif;width:100%;}
.jb3-card{background:#F7F5F0;border:1px solid #E7E3DC;border-radius:12px;padding:20px 4px 16px;}
.jb3-header{display:flex;align-items:baseline;justify-content:space-between;margin-bottom:20px;padding:0 20px;}
.jb3-title{font-size:16px;font-weight:700;color:#1C1917;letter-spacing:-.02em;}
.jb3-meta{font-family:'DM Mono',monospace;font-size:10px;color:#D5CFC5;letter-spacing:.08em;}
.jb3-col-heads{display:grid;grid-template-columns:32px 140px 1fr 56px 64px;gap:0 12px;padding:0 16px 8px;border-bottom:1px solid #F0ECE4;margin-bottom:4px;}
.jb3-col-head{font-family:'DM Mono',monospace;font-size:9px;font-weight:600;letter-spacing:.14em;text-transform:uppercase;color:#D5CFC5;}
.jb3-row{display:grid;grid-template-columns:32px 140px 1fr 56px 64px;gap:0 12px;align-items:center;padding:10px 16px;border-radius:8px;margin-bottom:2px;transition:background .15s;cursor:default;}
.jb3-row:hover{background:rgba(255,255,255,.025);}
.jb3-rank{font-family:'DM Mono',monospace;font-size:13px;font-weight:700;color:#D5CFC5;font-variant-numeric:tabular-nums;letter-spacing:-.02em;text-align:right;}
.jb3-rank-top{font-family:'DM Mono',monospace;font-size:13px;font-weight:700;color:#1E40AF;font-variant-numeric:tabular-nums;letter-spacing:-.02em;text-align:right;}
.jb3-name-cell{display:flex;flex-direction:column;gap:4px;min-width:0;}
.jb3-name{font-size:13px;font-weight:600;color:#1C1917;letter-spacing:-.01em;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}
.jb3-cat{display:inline-block;font-family:'DM Mono',monospace;font-size:9px;font-weight:600;letter-spacing:.1em;text-transform:uppercase;padding:1px 6px;border-radius:3px;width:fit-content;}
.jb3-bar-track{height:6px;background:#F0ECE4;border-radius:3px;overflow:hidden;}
.jb3-bar-fill{height:100%;border-radius:3px;}
.jb3-pct{font-family:'DM Mono',monospace;font-size:13px;font-weight:700;color:#1C1917;font-variant-numeric:tabular-nums;letter-spacing:-.02em;text-align:right;}
.jb3-count{font-family:'DM Mono',monospace;font-size:11px;color:#A8A29E;font-variant-numeric:tabular-nums;text-align:right;}
.jb3-divider{height:1px;background:linear-gradient(90deg,transparent,#E7E3DC,transparent);margin:6px 16px;}

/* ── Component 4: Salary Cards ── */
.jb4-grid{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;font-family:'Outfit',sans-serif;}
.jb4-card{position:relative;background:#F7F5F0;border:1px solid #E7E3DC;border-radius:12px;padding:20px 20px 18px;overflow:hidden;transition:border-color .18s,background .18s,transform .18s;cursor:default;}
.jb4-card:hover{border-color:#D5CFC5;background:#F0ECE4;transform:translateY(-1px);}
.jb4-stripe{position:absolute;top:0;left:0;right:0;height:3px;}
.jb4-level{font-family:'DM Mono',monospace;font-size:9.5px;font-weight:700;letter-spacing:.14em;text-transform:uppercase;margin-bottom:14px;display:flex;align-items:center;gap:7px;}
.jb4-level-dot{width:6px;height:6px;border-radius:50%;flex-shrink:0;}
.jb4-salary{font-family:'DM Mono',monospace;font-size:36px;font-weight:700;letter-spacing:-.03em;font-variant-numeric:tabular-nums;line-height:1;margin-bottom:4px;}
.jb4-range{font-family:'DM Mono',monospace;font-size:11px;color:#A8A29E;letter-spacing:.04em;margin-bottom:16px;}
.jb4-insight{font-size:12px;font-weight:500;color:#78716C;line-height:1.5;margin-bottom:16px;border-left:2px solid #E7E3DC;padding-left:10px;}
.jb4-insight strong{color:#1C1917;font-weight:600;}
.jb4-stats{display:grid;grid-template-columns:1fr 1fr;gap:10px;border-top:1px solid #F0ECE4;padding-top:14px;}
.jb4-stat-label{font-family:'DM Mono',monospace;font-size:9px;letter-spacing:.12em;text-transform:uppercase;color:#D5CFC5;margin-bottom:4px;}
.jb4-stat-val{font-family:'DM Mono',monospace;font-size:14px;font-weight:700;font-variant-numeric:tabular-nums;letter-spacing:-.02em;}
.jb4-prog-label{font-family:'DM Mono',monospace;font-size:9px;color:#D5CFC5;letter-spacing:.1em;text-transform:uppercase;margin-bottom:5px;margin-top:12px;}
.jb4-prog-track{height:4px;background:#F0ECE4;border-radius:2px;overflow:hidden;}
.jb4-prog-fill{height:100%;border-radius:2px;}
.jb4-hot{display:inline-flex;align-items:center;gap:4px;font-family:'DM Mono',monospace;font-size:9px;font-weight:700;letter-spacing:.1em;text-transform:uppercase;padding:2px 7px;border-radius:4px;position:absolute;top:14px;right:14px;}

/* ── Component 5: Match Score ── */
.jb5-wrap{font-family:'Outfit',sans-serif;}
.jb5-card{position:relative;background:#F7F5F0;border:1px solid #E7E3DC;border-radius:16px;padding:32px 32px 28px;overflow:hidden;}
.jb5-glow{position:absolute;top:-80px;left:50%;transform:translateX(-50%);width:500px;height:200px;pointer-events:none;border-radius:50%;filter:blur(40px);opacity:.5;}
.jb5-header{display:flex;align-items:flex-start;justify-content:space-between;margin-bottom:28px;position:relative;z-index:1;}
.jb5-pretext{font-family:'DM Mono',monospace;font-size:9.5px;font-weight:600;letter-spacing:.16em;text-transform:uppercase;color:#A8A29E;margin-bottom:8px;}
.jb5-verdict{font-size:22px;font-weight:700;color:#1C1917;letter-spacing:-.02em;line-height:1.25;max-width:340px;}
.jb5-ring-wrap{position:relative;flex-shrink:0;width:96px;height:96px;}
.jb5-ring-svg{width:96px;height:96px;transform:rotate(-90deg);}
.jb5-ring-track{fill:none;stroke:#F0ECE4;stroke-width:7;}
.jb5-ring-fill{fill:none;stroke-width:7;stroke-linecap:round;stroke-dasharray:263.9;}
.jb5-ring-number{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;font-family:'DM Mono',monospace;font-variant-numeric:tabular-nums;}
.jb5-ring-val{font-size:24px;font-weight:700;letter-spacing:-.03em;line-height:1;}
.jb5-ring-pct{font-size:10px;color:#A8A29E;letter-spacing:.06em;margin-top:1px;}
.jb5-bar-section{margin-bottom:24px;position:relative;z-index:1;}
.jb5-bar-labels{display:flex;justify-content:space-between;margin-bottom:6px;}
.jb5-bar-label-l{font-family:'DM Mono',monospace;font-size:9px;color:#D5CFC5;letter-spacing:.1em;text-transform:uppercase;}
.jb5-bar-label-r{font-family:'DM Mono',monospace;font-size:9px;letter-spacing:.1em;text-transform:uppercase;}
.jb5-bar-track{height:8px;background:#F0ECE4;border-radius:4px;overflow:hidden;position:relative;}
.jb5-bar-fill{height:100%;border-radius:4px;}
.jb5-skills-section{display:grid;grid-template-columns:1fr 1fr;gap:16px;margin-bottom:20px;position:relative;z-index:1;}
.jb5-skill-col-label{font-family:'DM Mono',monospace;font-size:9px;font-weight:700;letter-spacing:.14em;text-transform:uppercase;margin-bottom:8px;}
.jb5-skill-pills{display:flex;flex-wrap:wrap;gap:5px;}
.jb5-pill{font-family:'DM Mono',monospace;font-size:10px;font-weight:500;padding:3px 10px;border-radius:5px;white-space:nowrap;letter-spacing:.03em;}
.jb5-pill-match{color:#1D6B48;background:rgba(16,185,129,.09);border:1px solid rgba(16,185,129,.2);}
.jb5-pill-gap{color:#C8102E;background:rgba(244,63,94,.08);border:1px solid rgba(244,63,94,.18);}
.jb5-pill-gap-soft{color:#B45309;background:rgba(245,158,11,.08);border:1px solid rgba(245,158,11,.18);}
.jb5-guidance{display:flex;align-items:center;justify-content:space-between;border-top:1px solid #F0ECE4;padding-top:18px;position:relative;z-index:1;}
.jb5-guidance-text{font-size:13px;color:#78716C;line-height:1.5;max-width:340px;}
.jb5-guidance-text strong{color:#1C1917;font-weight:600;}
.jb5-btn-next{display:inline-flex;align-items:center;gap:6px;font-family:'Outfit',sans-serif;font-size:13px;font-weight:600;padding:10px 18px;border-radius:4px;border:none;cursor:pointer;white-space:nowrap;letter-spacing:0.02em;transition:all .15s;text-decoration:none;}
.jb5-state-high .jb5-glow{background:#1D6B48;}
.jb5-state-high .jb5-ring-fill{stroke:#1D6B48;}
.jb5-state-high .jb5-bar-fill{background:linear-gradient(90deg,#D1FAE5,#1D6B48,#059669);}
.jb5-state-high .jb5-bar-label-r{color:#1D6B48;}
.jb5-state-high .jb5-ring-val{color:#1D6B48;}
.jb5-state-high .jb5-btn-next{background:#1D6B48;color:#ECFDF5;}
.jb5-state-mid .jb5-glow{background:#1E40AF;}
.jb5-state-mid .jb5-ring-fill{stroke:#1E40AF;}
.jb5-state-mid .jb5-bar-fill{background:linear-gradient(90deg,#DBEAFE,#1E40AF,#4F78D4);}
.jb5-state-mid .jb5-bar-label-r{color:#4F78D4;}
.jb5-state-mid .jb5-ring-val{color:#4F78D4;}
.jb5-state-mid .jb5-btn-next{background:#1E40AF;color:#fff;}
.jb5-state-low .jb5-glow{background:#B45309;}
.jb5-state-low .jb5-ring-fill{stroke:#B45309;}
.jb5-state-low .jb5-bar-fill{background:linear-gradient(90deg,#FEF3C7,#B45309,#B45309);}
.jb5-state-low .jb5-bar-label-r{color:#B45309;}
.jb5-state-low .jb5-ring-val{color:#B45309;}
.jb5-state-low .jb5-btn-next{background:rgba(245,158,11,.12);color:#B45309;border:1px solid rgba(245,158,11,.3);}

/* ── Job cards — Quality Signal System (browse_jobs.py) ─── */

/* Base card */
.jc{
  position:relative;background:#FFFFFF;
  border:1px solid #E7E3DC;border-top-width:1px;
  margin-bottom:8px;
  transition:border-color 0.15s ease,box-shadow 0.18s ease;
  font-family:'Outfit',sans-serif;
  overflow:hidden;
}
.jc:hover{
  border-color:#C8102E !important;
  box-shadow:0 4px 16px rgba(200,16,46,0.08);
}

/* ── Tier borders ── */
.jc-tier-strong{
  background:#FEFFFE;
  border-top:2px solid #1D6B48 !important;
}
.jc-tier-good{
  border-top:1px solid #1E40AF !important;
}
.jc-tier-partial{
  border-top:1px solid #D5CFC5 !important;
}

/* ── Quality tag (top-right corner) ── */
.jc-qtag{
  position:absolute;top:11px;right:14px;
  font-family:'DM Mono',monospace;font-size:9px;font-weight:400;
  letter-spacing:0.09em;text-transform:uppercase;
  padding:2px 8px;border-radius:2px;
  z-index:1;pointer-events:none;
}
.jc-qtag-strong{
  color:#1D6B48;background:rgba(29,107,72,0.07);
  border:1px solid rgba(29,107,72,0.18);
}
.jc-qtag-partial{
  color:#A8A29E;background:rgba(168,162,158,0.06);
  border:1px solid rgba(168,162,158,0.18);
}

/* ── Header row ── */
.jc-top{display:flex;align-items:flex-start;gap:13px;padding:14px 20px 12px;border-bottom:1px solid #F0ECE4;}
.jc-circle{width:38px;height:38px;border-radius:6px;display:flex;align-items:center;justify-content:center;font-family:'DM Mono',monospace;font-size:15px;font-weight:500;flex-shrink:0;border:1px solid rgba(0,0,0,0);}
.jc-head{flex:1;min-width:0;padding-right:90px;}
.jc-title-row{display:flex;align-items:center;gap:8px;margin-bottom:5px;flex-wrap:wrap;}
.jc-title{font-family:'Outfit',sans-serif;font-size:15px;font-weight:700;color:#1C1917;line-height:1.25;letter-spacing:-0.01em;margin:0;flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}
.jc-meta{display:flex;align-items:center;flex-wrap:wrap;gap:5px;font-size:12px;color:#78716C;font-family:'Outfit',sans-serif;}
.jc-company{font-weight:500;color:#57534E;}
.jc-dot{width:3px;height:3px;border-radius:50%;background:#D5CFC5;display:inline-block;flex-shrink:0;}
.jc-badge{display:inline-flex;align-items:center;font-size:10px;font-weight:600;letter-spacing:0.06em;text-transform:uppercase;padding:2px 7px;border:1px solid rgba(0,0,0,0);line-height:1.5;white-space:nowrap;border-radius:2px;font-family:'Outfit',sans-serif;}
.jc-time{font-family:'DM Mono',monospace;font-size:10px;font-weight:400;letter-spacing:0.02em;white-space:nowrap;}
.jc-ai-badge{font-family:'DM Mono',monospace;font-size:9px;font-weight:400;letter-spacing:0.09em;text-transform:uppercase;color:#1E40AF;background:rgba(30,64,175,0.07);border:1px solid rgba(30,64,175,0.18);padding:1px 6px;border-radius:2px;}

/* ── Data row (salary + work type) ── */
.jc-mid{display:flex;align-items:center;justify-content:space-between;padding:8px 20px;border-bottom:1px solid #F0ECE4;flex-wrap:wrap;gap:8px;}
.jc-salary-wrap{display:flex;align-items:center;gap:6px;}
.jc-sal-icon{font-size:12px;flex-shrink:0;}
.jc-salary{font-family:'DM Mono',monospace;font-size:13px;font-weight:600;letter-spacing:0.01em;}
.jc-mid-r{display:flex;align-items:center;gap:5px;}
.jc-source{font-family:'DM Mono',monospace;font-size:9px;font-weight:400;letter-spacing:0.12em;text-transform:uppercase;color:#A8A29E;border:1px solid #E7E3DC;padding:2px 7px;border-radius:2px;}

/* ── Skills row ── */
.jc-skills{display:flex;align-items:center;flex-wrap:wrap;gap:5px;padding:8px 20px;border-bottom:1px solid #F0ECE4;min-height:36px;}
.jc-pill{font-family:'DM Mono',monospace;font-size:10px;font-weight:400;color:#57534E;background:#F0ECE4;border:1px solid #E7E3DC;border-radius:2px;padding:2px 8px;letter-spacing:0.02em;white-space:nowrap;}
.jc-more{font-family:'Outfit',sans-serif;font-size:10px;color:#A8A29E;margin-left:2px;}

/* ── Footer row ── */
.jc-bot{display:flex;align-items:flex-end;justify-content:space-between;padding:10px 20px 13px;gap:14px;}
.jc-desc{font-size:12px;color:#78716C;line-height:1.65;font-family:'Outfit',sans-serif;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;flex:1;min-width:0;margin:0;}
.jc-footer-r{display:flex;align-items:center;gap:8px;flex-shrink:0;}
.jc-apply{
  display:inline-flex;align-items:center;gap:6px;
  font-family:'Outfit',sans-serif;font-size:12px;font-weight:600;
  color:#1C1917;background:#F7F5F0;
  border:1px solid #D5CFC5;border-radius:4px;
  padding:7px 16px;white-space:nowrap;
  text-decoration:none;letter-spacing:0.02em;
  flex-shrink:0;
  transition:all 0.15s;
}
.jc-apply:hover{background:#1C1917;color:#F7F5F0;border-color:#1C1917;}

/* ── Score bar (thin accent at very bottom of strong cards) ── */
.jc-tier-strong .jc-score-bar{
  display:block;height:2px;
  background:linear-gradient(90deg,rgba(29,107,72,0.4) 0%,rgba(29,107,72,0) 100%);
}
.jc-score-bar{display:none;}

/* ── Premium search bar ─────────────────────────────────────────────────── */
.jb-search-wrap [data-testid="stTextInput"] input {
  height:52px !important;
  font-family:'Outfit',sans-serif !important;
  font-size:15px !important;
  color:#1C1917 !important;
  background:#FFFFFF !important;
  border:1px solid #D5CFC5 !important;
  border-radius:8px !important;
  padding:0 18px 0 44px !important;
  box-shadow:0 1px 3px rgba(0,0,0,0.04) !important;
  transition:border-color 0.15s,box-shadow 0.18s !important;
  letter-spacing:-0.01em !important;
}
.jb-search-wrap [data-testid="stTextInput"] input::placeholder {
  color:rgba(28,25,23,0.3) !important;
  font-style:normal !important;
}
.jb-search-wrap [data-testid="stTextInput"] input:focus {
  border-color:#C8102E !important;
  box-shadow:0 0 0 3px rgba(200,16,46,0.08),0 1px 3px rgba(0,0,0,0.04) !important;
  outline:none !important;
}
/* Search icon overlay (decorative — injected via CSS content) */
.jb-search-wrap [data-testid="stTextInput"] {
  position:relative !important;
}
.jb-search-wrap [data-testid="stTextInput"]::before {
  content:'🔍';
  position:absolute;left:14px;top:50%;transform:translateY(-50%);
  font-size:16px;z-index:10;pointer-events:none;
  line-height:1;
}

/* ── Overview hero (overview.py) ──────────────────────── */
.ov-hero{position:relative;background:#F7F5F0;border:1px solid #E7E3DC;overflow:hidden;margin-bottom:28px;font-family:'Outfit',sans-serif;}
.ov-hero::before{content:'';position:absolute;inset:0;background-image:linear-gradient(rgba(200,16,46,0.02) 1px,rgba(0,0,0,0) 1px),linear-gradient(90deg,rgba(200,16,46,0.02) 1px,rgba(0,0,0,0) 1px);background-size:40px 40px;pointer-events:none;z-index:0;}
.ov-hero::after{content:'';position:absolute;top:-80px;left:50%;transform:translateX(-50%);width:700px;height:280px;background:radial-gradient(ellipse,rgba(29,107,72,0.04) 0%,rgba(0,0,0,0) 68%);pointer-events:none;z-index:0;}
.ov-bar{display:flex;align-items:center;justify-content:space-between;padding:10px 28px;border-bottom:1px solid #E7E3DC;font-family:'DM Mono',monospace;font-size:9px;letter-spacing:0.14em;color:#A8A29E;text-transform:uppercase;position:relative;z-index:1;}
.ov-bar-live{display:flex;align-items:center;gap:7px;color:#1D6B48;}
.ov-bar-live::before{content:'';width:6px;height:6px;border-radius:50%;background:#1D6B48;animation:ov-pulse 2s ease-in-out infinite;}
@keyframes ov-pulse{0%,100%{opacity:1;}50%{opacity:0.25;}}
.ov-body{display:grid;grid-template-columns:1fr 1px 300px;position:relative;z-index:1;min-height:220px;}
.ov-left{padding:40px 48px 36px;display:flex;flex-direction:column;justify-content:center;opacity:0;transform:translateY(14px);animation:ov-up 0.55s cubic-bezier(0.22,1,0.36,1) 0.08s forwards;}
@keyframes ov-up{to{opacity:1;transform:translateY(0);}}
.ov-count-label{font-family:'Outfit',sans-serif;font-size:10px;font-weight:600;letter-spacing:0.18em;text-transform:uppercase;color:#A8A29E;margin-bottom:10px;}
.ov-count{font-family:'DM Mono',monospace;font-size:clamp(64px,8vw,96px);font-weight:500;color:#1C1917;line-height:1;letter-spacing:-0.04em;margin-bottom:20px;font-variant-numeric:tabular-nums;}
.ov-tagline{display:flex;align-items:center;flex-wrap:wrap;gap:0;font-size:12px;font-family:'Outfit',sans-serif;color:#A8A29E;}
.ov-tag-dot{width:5px;height:5px;border-radius:50%;background:#1D6B48;margin-right:6px;animation:ov-pulse 2s ease-in-out infinite;flex-shrink:0;}
.ov-tag-sep{margin:0 10px;color:#D5CFC5;}
.ov-divider{background:#E7E3DC;}
.ov-right{display:flex;flex-direction:column;}
.ov-stat{flex:1;padding:22px 26px;border-bottom:1px solid #E7E3DC;opacity:0;transform:translateX(10px);animation:ov-right-in 0.45s cubic-bezier(0.22,1,0.36,1) forwards;}
.ov-stat:last-child{border-bottom:none;}
.ov-stat:nth-child(1){animation-delay:0.22s;}
.ov-stat:nth-child(2){animation-delay:0.32s;}
.ov-stat:nth-child(3){animation-delay:0.42s;}
@keyframes ov-right-in{to{opacity:1;transform:translateX(0);}}
.ov-stat-lbl{font-family:'DM Mono',monospace;font-size:9px;font-weight:400;letter-spacing:0.14em;text-transform:uppercase;color:#A8A29E;margin-bottom:7px;}
.ov-stat-val{font-family:'DM Mono',monospace;font-size:28px;font-weight:500;line-height:1;letter-spacing:-0.03em;margin-bottom:4px;}
.ov-stat-hint{font-size:11px;font-family:'Outfit',sans-serif;color:#78716C;line-height:1.4;}
.ov-footer{display:flex;align-items:center;justify-content:space-between;padding:13px 28px;border-top:1px solid #E7E3DC;position:relative;z-index:1;opacity:0;animation:ov-up 0.4s cubic-bezier(0.22,1,0.36,1) 0.52s forwards;}
.ov-cta{font-family:'Outfit',sans-serif;font-size:13px;font-weight:600;color:#C8102E;display:flex;align-items:center;gap:6px;cursor:default;letter-spacing:0.01em;}
.ov-badge{font-family:'DM Mono',monospace;font-size:9px;font-weight:400;letter-spacing:0.12em;text-transform:uppercase;color:#1D6B48;background:rgba(29,107,72,0.07);border:1px solid rgba(29,107,72,0.20);padding:4px 11px;}

/* ── Overview metric cards (overview.py) ──────────────── */
.mc-grid{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin-bottom:28px;}
.mc-card{display:flex;flex-direction:column;background:#FFFFFF;border:1px solid #E7E3DC;overflow:hidden;opacity:0;transform:translateY(10px);animation:mc-up 0.45s cubic-bezier(0.22,1,0.36,1) forwards;transition:border-color 0.15s ease,box-shadow 0.15s ease;}
.mc-card:hover{border-color:#D5CFC5;box-shadow:0 2px 12px rgba(0,0,0,0.06);}
@keyframes mc-up{to{opacity:1;transform:translateY(0);}}
.mc-accent{height:3px;width:100%;flex-shrink:0;}
.mc-body{padding:18px 20px;flex:1;}
.mc-label{font-family:'Outfit',sans-serif;font-size:10px;font-weight:600;letter-spacing:0.10em;text-transform:uppercase;color:#A8A29E;margin-bottom:10px;}
.mc-value{font-family:'DM Mono',monospace;font-size:28px;font-weight:500;line-height:1;letter-spacing:-0.02em;margin-bottom:6px;font-variant-numeric:tabular-nums;}
.mc-context{font-family:'Outfit',sans-serif;font-size:11px;color:#78716C;line-height:1.4;}

/* ── Overview skill leaderboard (overview.py) ─────────── */
.lb-wrap{background:#FFFFFF;border:1px solid #E7E3DC;overflow:hidden;margin-bottom:28px;}
.lb-head{display:grid;grid-template-columns:36px 1fr 160px 56px;gap:12px;padding:10px 20px;border-bottom:1px solid #E7E3DC;}
.lb-head span{font-family:'DM Mono',monospace;font-size:9px;font-weight:400;letter-spacing:0.14em;text-transform:uppercase;color:#A8A29E;}
.lb-head span:last-child{text-align:right;}
.lb-row{display:grid;grid-template-columns:36px 1fr 160px 56px;align-items:center;gap:12px;padding:0 20px;height:44px;border-bottom:1px solid #F0ECE4;transition:background 0.15s ease;}
.lb-row:last-child{border-bottom:none;}
.lb-row:hover{background:#FAF8F4;}
.lb-rank{font-family:'DM Mono',monospace;font-size:13px;font-weight:500;text-align:center;line-height:1;}
.lb-name{font-family:'Outfit',sans-serif;font-size:13px;font-weight:600;letter-spacing:0.01em;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}
.lb-track{height:4px;background:#F0ECE4;overflow:hidden;}
.lb-bar{height:100%;transition:width 0.85s cubic-bezier(0.22,1,0.36,1);}
.lb-pct{text-align:right;}

/* ── Fix 1: Salary range bars (financial instrument) ─────── */
.sr-wrap{background:#F0ECE4;border:1px solid #E7E3DC;border-radius:12px;padding:20px 24px;margin-bottom:24px;}
.sr-head{display:flex;align-items:baseline;justify-content:space-between;margin-bottom:18px;}
.sr-title{font-family:'Playfair Display',serif;font-size:15px;font-weight:800;color:#1C1917;letter-spacing:-0.01em;}
.sr-sub{font-family:'DM Mono',monospace;font-size:9px;font-weight:500;letter-spacing:0.12em;text-transform:uppercase;color:#A8A29E;}
.sr-row{display:grid;grid-template-columns:72px 1fr 100px;align-items:center;gap:16px;padding:11px 0;border-bottom:1px solid #F0ECE4;}
.sr-row:last-child{border-bottom:none;}
.sr-level{font-family:'DM Mono',monospace;font-size:10px;font-weight:700;letter-spacing:0.1em;text-transform:uppercase;}
.sr-track{position:relative;height:3px;background:#E7E3DC;border-radius:2px;}
.sr-fill{position:absolute;height:3px;border-radius:2px;top:0;}
.sr-dot{position:absolute;width:11px;height:11px;border-radius:50%;top:50%;transform:translate(-50%,-50%);box-shadow:0 0 0 3px #F0ECE4;}
.sr-range{font-family:'DM Mono',monospace;font-size:10px;color:#A8A29E;white-space:nowrap;text-align:right;line-height:1.5;}
.sr-med{font-size:12px;font-weight:700;}

/* ── Fix 2: Skill chips (quick search) ──────────────────── */
.sc-section{margin-bottom:28px;}
.sc-label{font-family:'DM Mono',monospace;font-size:9px;font-weight:600;letter-spacing:0.14em;text-transform:uppercase;color:#A8A29E;margin-bottom:12px;}
.sc-wrap{display:flex;flex-wrap:wrap;gap:8px;}
.sc-chip{display:inline-flex;align-items:center;gap:8px;padding:8px 14px;background:#F0ECE4;border:1px solid #E7E3DC;border-radius:6px;cursor:pointer;transition:border-color 0.15s,background 0.15s,transform 0.12s;text-decoration:none;}
.sc-chip:hover{border-color:rgba(30,64,175,0.50);background:rgba(30,64,175,0.05);transform:translateY(-1px);}
.sc-name{font-family:'Outfit',sans-serif;font-size:13px;font-weight:600;color:#1C1917;line-height:1;}
.sc-cnt{font-family:'DM Mono',monospace;font-size:10px;color:#A8A29E;letter-spacing:0.03em;}

/* ── Fix 3: Filter bar (browse_jobs.py) ─────────────────── */
.fb-bar{background:#F0ECE4;border:1px solid #E7E3DC;border-radius:10px;padding:10px 16px;margin-bottom:12px;display:flex;align-items:center;gap:6px;flex-wrap:wrap;}
.fb-sep{width:1px;height:18px;background:#E7E3DC;flex-shrink:0;margin:0 2px;}
.fb-pills{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:16px;}
.fb-pill{display:inline-flex;align-items:center;gap:5px;padding:3px 10px 3px 12px;background:rgba(30,64,175,0.08);border:1px solid rgba(30,64,175,0.28);border-radius:20px;font-size:12px;color:#1E40AF;font-family:'Outfit',sans-serif;font-weight:500;}
.fb-x{font-size:11px;cursor:pointer;color:#1E40AF;font-weight:700;margin-left:1px;opacity:0.8;}
.fb-x:hover{opacity:1;}

/* ── Fix 4: Career step indicator ───────────────────────── */
.si-wrap{display:flex;align-items:center;margin-bottom:32px;padding:18px 24px;background:#F0ECE4;border:1px solid #E7E3DC;border-radius:12px;}
.si-item{display:flex;align-items:center;gap:10px;}
.si-circle{width:30px;height:30px;border-radius:50%;display:flex;align-items:center;justify-content:center;font-family:'DM Mono',monospace;font-size:11px;font-weight:700;flex-shrink:0;border:2px solid;}
.si-done{background:#1D6B48;border-color:#1D6B48;color:#fff;}
.si-active{background:#1E40AF;border-color:#1E40AF;color:#fff;}
.si-future{background:rgba(0,0,0,0);border-color:#E7E3DC;color:#D5CFC5;}
.si-text{display:flex;flex-direction:column;}
.si-num{font-family:'DM Mono',monospace;font-size:9px;letter-spacing:0.12em;text-transform:uppercase;}
.si-name{font-family:'Outfit',sans-serif;font-size:13px;font-weight:600;}
.si-done-lbl{color:#1D6B48;}.si-active-lbl{color:#1C1917;}.si-future-lbl{color:#D5CFC5;}
.si-line{flex:1;height:1px;margin:0 12px;}
.si-line-done{background:#1D6B48;}.si-line-pend{background:#E7E3DC;}

/* ── Fix 5: Ask empty state ─────────────────────────────── */
.ae-wrap{padding:8px 0 24px;}
.ae-headline{font-family:'Playfair Display',serif;font-size:16px;font-weight:800;color:#1C1917;margin-bottom:4px;letter-spacing:-0.01em;}
.ae-sub{font-size:12px;color:#A8A29E;margin-bottom:18px;font-family:'DM Mono',monospace;letter-spacing:0.04em;}
.ae-chips{display:flex;flex-direction:column;gap:8px;margin-bottom:20px;}
.ae-chip{padding:11px 18px;background:#F0ECE4;border:1px solid #E7E3DC;border-radius:8px;font-size:13px;color:#78716C;cursor:pointer;transition:border-color 0.15s,color 0.15s,background 0.15s;font-family:'Outfit',sans-serif;display:flex;align-items:center;gap:10px;}
.ae-chip:hover{border-color:rgba(30,64,175,0.40);color:#1C1917;background:rgba(30,64,175,0.04);}
.ae-chip-icon{font-size:15px;flex-shrink:0;}
.ae-fact{background:rgba(30,64,175,0.04);border:1px solid rgba(30,64,175,0.10);border-radius:10px;padding:12px 18px;font-size:12px;color:#A8A29E;font-family:'DM Mono',monospace;letter-spacing:0.03em;line-height:1.6;}

/* ── Sidebar live counter ────────────────────────────────── */
.sb-live{background:rgba(29,107,72,0.05);border:1px solid rgba(29,107,72,0.16);border-radius:6px;padding:12px 14px;margin:12px 12px 8px;}
.sb-live-top{display:flex;align-items:center;justify-content:space-between;margin-bottom:6px;}
.sb-live-dot{width:6px;height:6px;border-radius:50%;background:#1D6B48;animation:sb-pulse 2.2s ease-in-out infinite;}
@keyframes sb-pulse{0%,100%{opacity:1;box-shadow:0 0 0 0 rgba(29,107,72,0.4);}50%{opacity:0.6;box-shadow:0 0 0 4px rgba(29,107,72,0);}}
.sb-live-num{font-family:'DM Mono',monospace;font-size:22px;font-weight:500;color:#1D6B48;letter-spacing:-0.02em;line-height:1;}
.sb-live-label{font-family:'DM Mono',monospace;font-size:8px;font-weight:400;letter-spacing:0.14em;text-transform:uppercase;color:#A8A29E;}
.sb-live-ts{font-family:'DM Mono',monospace;font-size:8px;color:#D5CFC5;margin-top:5px;}
</style>"""


def _strip_style_block(css: str) -> str:
    s = css.strip()
    if s.startswith("<style>"):
        s = s[7:]
    if s.endswith("</style>"):
        s = s[:-8]
    return s.strip()


def _split_css_imports(body: str) -> tuple[str, str]:
    """Return (concatenated @import lines, remainder). @import must stay first."""
    imports: list[str] = []
    rest: list[str] = []
    for line in body.splitlines():
        if line.lstrip().startswith("@import"):
            imports.append(line)
        else:
            rest.append(line)
    return "\n".join(imports).strip(), "\n".join(rest).strip()


def build_global_css() -> str:
    """Single injected stylesheet: fonts first, then design tokens + components + app shell."""
    shell_path = Path(__file__).with_name("layout_shell.css")
    shell = _strip_style_block(shell_path.read_text(encoding="utf-8"))
    shell_imports, shell_rest = _split_css_imports(shell)
    design = _strip_style_block(DESIGN_CSS)
    comp = _strip_style_block(COMPONENT_CSS)
    _, comp_rest = _split_css_imports(comp)
    imports = shell_imports.strip()
    parts = [imports, design, comp_rest, shell_rest]
    inner = "\n\n".join(p for p in parts if p)
    return f"<style>\n{inner}\n</style>"


GLOBAL_CSS = build_global_css()


def chart(
    fig: go.Figure,
    title: str | None = None,
    height: int = 380,
    subtitle: str | None = None,
    source: str | None = None,
) -> go.Figure:
    """Apply JobeAI Financial Editorial theme to any Plotly figure.

    Parameters
    ----------
    title    : headline rendered above the chart (Playfair Display)
    height   : pixel height (small=250, standard=380, large=500)
    subtitle : muted sub-headline rendered below title
    source   : data-source note shown at bottom-left
    """
    title_text: str | None = None
    if title:
        if subtitle:
            title_text = (
                f"<b style='color:#1C1917;font-family:Playfair Display,Georgia,serif;"
                f"font-size:15px;font-weight:700'>{title}</b>"
                f"<br><sup style='color:#78716C;font-family:Outfit,sans-serif;"
                f"font-size:11px;font-weight:400'>{subtitle}</sup>"
            )
        else:
            title_text = (
                f"<b style='color:#1C1917;font-family:Playfair Display,Georgia,serif;"
                f"font-size:15px;font-weight:700'>{title}</b>"
            )

    annotations: list[dict] = []
    if source:
        annotations.append(dict(
            text=f"Source: {source}",
            xref="paper", yref="paper",
            x=0, y=-0.14,
            showarrow=False,
            font=dict(size=10, color="#A8A29E", family="Outfit, sans-serif"),
            xanchor="left",
        ))

    layout: dict = dict(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(
            family="Outfit, system-ui, sans-serif",
            color="#57534E",
            size=12,
        ),
        height=height,
        margin=dict(l=0, r=0, t=44 if title_text else 20, b=0),
        xaxis=dict(
            gridcolor="#E7E3DC",
            zerolinecolor="#E7E3DC",
            tickfont=dict(size=11, color="#78716C", family="DM Mono, monospace"),
            linecolor="#E7E3DC",
        ),
        yaxis=dict(
            gridcolor="#E7E3DC",
            zerolinecolor="#E7E3DC",
            tickfont=dict(size=11, color="#78716C", family="DM Mono, monospace"),
            linecolor="#E7E3DC",
        ),
        title=dict(
            text=title_text,
            x=0,
            xanchor="left",
            font=dict(family="Playfair Display, Georgia, serif", size=15, color="#1C1917"),
        ) if title_text else None,
        annotations=annotations if annotations else [],
        hoverlabel=dict(
            bgcolor="#FFFFFF",
            bordercolor="#D5CFC5",
            font=dict(
                family="Outfit, sans-serif",
                size=12,
                color="#1C1917",
            ),
        ),
        legend=dict(
            bgcolor="rgba(0,0,0,0)",
            bordercolor="rgba(0,0,0,0)",
            font=dict(size=12, color="#57534E", family="Outfit, sans-serif"),
        ),
        colorway=[
            "#C8102E",  # signal red
            "#1D6B48",  # forest green
            "#1E40AF",  # deep blue
            "#B45309",  # amber
            "#6D28D9",  # violet
            "#0C7AB0",  # ocean
            "#78716C",  # muted ink
        ],
    )

    if title_text:
        layout.pop("title", None)
        fig.update_layout(
            title=dict(
                text=title_text,
                x=0,
                xanchor="left",
                pad=dict(l=0),
            )
        )

    fig.update_layout(**{k: v for k, v in layout.items() if k != "title"})
    return fig
         