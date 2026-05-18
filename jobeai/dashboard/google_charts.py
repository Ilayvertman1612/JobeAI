"""
Google Charts integration for JobeAI.
Renders interactive charts via st.components.v1.html().
"""
import json
import streamlit as st
import streamlit.components.v1 as components


# ── Design constants (match theme.py exactly) ─────────────────────────────────
from jobeai.dashboard.theme import (
    AMBER,
    BG,
    BORDER,
    CARD,
    GROWTH,
    INK,
    INK_3,
    LINK,
    OCEAN,
    PALETTE,
    SIGNAL,
    SURFACE,
    VIOLET,
)

TEXT = INK
TEXT_MUTED = INK_3
CARD_BG = CARD
GRID = SURFACE

CHART_STYLE = f"""
  backgroundColor: {{
    fill: '{CARD_BG}',
    stroke: '{BORDER}',
    strokeWidth: 1
  }},
  fontName: 'Outfit',
  titleTextStyle: {{
    fontName: 'Playfair Display',
    fontSize: 16,
    bold: true,
    color: '{TEXT}',
  }},
  legendTextStyle: {{
    fontName: 'Outfit',
    fontSize: 12,
    color: '{TEXT_MUTED}',
  }},
  tooltip: {{
    textStyle: {{
      fontName: 'Outfit',
      fontSize: 13,
      color: '{TEXT}',
    }},
    showColorCode: true,
  }},
  hAxis: {{
    textStyle: {{
      fontName: 'DM Mono',
      fontSize: 11,
      color: '{TEXT_MUTED}',
    }},
    gridlines: {{ color: '{GRID}' }},
    minorGridlines: {{ color: '{GRID}' }},
    baselineColor: '{BORDER}',
  }},
  vAxis: {{
    textStyle: {{
      fontName: 'DM Mono',
      fontSize: 11,
      color: '{TEXT_MUTED}',
    }},
    gridlines: {{ color: '{GRID}' }},
    minorGridlines: {{ color: '{GRID}' }},
    baselineColor: '{BORDER}',
  }},
"""


def _esc(s: str) -> str:
    """Escape a Python string for safe inclusion in a JS string literal."""
    return json.dumps(str(s))[1:-1]


def _base_html(chart_js: str, height: int = 400) -> str:
    """Wrap chart JS in full HTML page."""
    return f"""
<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8">
  <link href="https://fonts.googleapis.com/css2?family=Playfair+Display:wght@700;800&family=DM+Mono:wght@400;500&family=Outfit:wght@400;500;600&display=swap" rel="stylesheet">
  <script src="https://www.gstatic.com/charts/loader.js"></script>
  <style>
    * {{ margin:0; padding:0; box-sizing:border-box; }}
    body {{
      background: {CARD_BG};
      font-family: 'Outfit', sans-serif;
    }}
    .chart-container {{
      padding: 8px;
      background: {CARD_BG};
      border: 1px solid {BORDER};
      border-radius: 10px;
    }}
    .insight {{
      display: flex;
      align-items: center;
      gap: 8px;
      padding: 8px 12px;
      background: {BG};
      border-radius: 6px;
      margin-top: 8px;
      font-family: 'Outfit', sans-serif;
      font-size: 12px;
      color: {TEXT_MUTED};
    }}
    .insight strong {{
      color: {TEXT};
    }}
  </style>
  <script>
    google.charts.load('current', {{
      packages: ['corechart', 'bar', 'gauge',
                 'timeline', 'treemap', 'sankey'],
      language: 'en'
    }});
    google.charts.setOnLoadCallback(function() {{
      {chart_js}
    }});
  </script>
</head>
<body>
  <div class="chart-container">
    <div id="chart_div"></div>
  </div>
</body>
</html>
"""


def skills_bar_chart(skills_data: list, height: int = 500) -> None:
    """Horizontal bar chart of top skills by demand.

    skills_data: [{'name': str, 'pct': int, 'count': int}]
    """
    if not skills_data:
        st.info("No skills data available")
        return

    rows = []
    for i, s in enumerate(skills_data[:15]):
        color = PALETTE[i % len(PALETTE)]
        if i == 0:
            color = "#C8102E"
        elif i < 3:
            color = "#1E40AF"
        name = _esc(s["name"])
        pct = int(s.get("pct", 0))
        count = int(s.get("count", 0))
        rows.append(
            f"['{name}', {pct}, "
            f"'{color}', "
            f"'<b>{name}</b>: "
            f"{pct}% of jobs "
            f"({count:,} postings)']"
        )

    rows_js = ",\n".join(rows)
    top = _esc(skills_data[0]["name"]) if skills_data else ""
    top_pct = skills_data[0].get("pct", 0) if skills_data else 0

    chart_js = f"""
      var data = new google.visualization.DataTable();
      data.addColumn('string', 'Skill');
      data.addColumn('number', 'Market Share %');
      data.addColumn({{type:'string', role:'style'}});
      data.addColumn({{type:'string', role:'tooltip', p:{{html:true}}}});
      data.addRows([{rows_js}]);

      var options = {{
        title: 'Top Skills by Market Demand',
        {CHART_STYLE}
        bars: 'horizontal',
        bar: {{ groupWidth: '70%' }},
        legend: {{ position: 'none' }},
        hAxis: {{
          title: 'Share of Job Postings (%)',
          textStyle: {{ fontName: 'DM Mono', fontSize: 11, color: '{TEXT_MUTED}' }},
          gridlines: {{ color: '{GRID}' }},
          baselineColor: '{BORDER}',
        }},
        vAxis: {{
          textStyle: {{ fontName: 'Outfit', fontSize: 12, color: '{TEXT}', bold: false }},
        }},
        chartArea: {{ left: 120, right: 80, top: 60, bottom: 40, width: '100%', height: '85%' }},
        tooltip: {{ isHtml: true }},
        animation: {{ startup: true, duration: 800, easing: 'out' }},
        width: '100%',
        height: {height - 60},
      }};

      var chart = new google.visualization.BarChart(document.getElementById('chart_div'));
      chart.draw(data, options);

      var insight = document.createElement('div');
      insight.className = 'insight';
      insight.innerHTML = '\\ud83d\\udca1 <strong>{top}</strong> leads with {top_pct}% market share';
      document.querySelector('.chart-container').appendChild(insight);
    """

    components.html(_base_html(chart_js, height), height=height, scrolling=False)


def salary_range_chart(salary_data: list, height: int = 380) -> None:
    """Candlestick-style salary range chart.

    salary_data: [{'seniority': str, 'salary_min': float,
                   'median': float, 'salary_max': float}]
    """
    if not salary_data:
        st.info("No salary data available")
        return

    ORDER = ["intern", "junior", "mid", "senior", "lead", "staff", "principal", "director"]
    seen: set[str] = set()
    filtered = []
    for r in sorted(
        [r for r in salary_data
         if r.get("seniority", "").lower() in ORDER
         and r.get("salary_min") and r.get("salary_max")],
        key=lambda x: ORDER.index(x["seniority"].lower())
        if x["seniority"].lower() in ORDER else 99,
    ):
        level = r["seniority"].lower()
        if level not in seen:
            seen.add(level)
            filtered.append(r)

    if not filtered:
        st.info("No salary data with seniority")
        return

    rows = []
    for r in filtered:
        level = _esc(r["seniority"].title())
        s_min = int(r.get("salary_min", 0))
        s_max = int(r.get("salary_max", 0))
        median = int(r.get("median", 0) or (s_min + s_max) / 2)
        rows.append(
            f"['{level}', {s_min}, {median - 5000}, {median + 5000}, {s_max}]"
        )

    rows_js = ",\n".join(rows)

    senior = next((r for r in filtered if "senior" in r.get("seniority", "").lower()), None)
    junior = next((r for r in filtered if "junior" in r.get("seniority", "").lower()), None)
    gap = ""
    if senior and junior:
        s_med = int(senior.get("median", 0) or 0)
        j_med = int(junior.get("median", 0) or 0)
        if j_med > 0:
            mult = round(s_med / j_med, 1)
            gap = f"Senior earns <strong>{mult}\\u00d7</strong> more than Junior (${s_med // 1000}k vs ${j_med // 1000}k)"

    chart_js = f"""
      var data = new google.visualization.DataTable();
      data.addColumn('string', 'Level');
      data.addColumn('number', 'Min');
      data.addColumn('number', 'Opening');
      data.addColumn('number', 'Closing');
      data.addColumn('number', 'Max');
      data.addRows([{rows_js}]);

      var options = {{
        title: 'Salary Ranges by Seniority',
        {CHART_STYLE}
        legend: {{ position: 'none' }},
        bar: {{ groupWidth: '60%' }},
        candlestick: {{
          fallingColor: {{ strokeWidth: 0, fill: '#1D6B48' }},
          risingColor: {{ strokeWidth: 0, fill: '#1D6B48' }}
        }},
        vAxis: {{
          title: 'Annual Salary (USD)',
          format: '$#,###',
          textStyle: {{ fontName: 'DM Mono', fontSize: 11, color: '{TEXT_MUTED}' }},
          gridlines: {{ color: '{GRID}' }},
        }},
        chartArea: {{ left: 90, right: 20, top: 60, bottom: 50, width: '100%', height: '80%' }},
        animation: {{ startup: true, duration: 1000, easing: 'out' }},
        width: '100%',
        height: {height - 60},
      }};

      var chart = new google.visualization.CandlestickChart(document.getElementById('chart_div'));
      chart.draw(data, options);

      var insight = document.createElement('div');
      insight.className = 'insight';
      insight.innerHTML = '\\ud83d\\udcb0 {gap}';
      document.querySelector('.chart-container').appendChild(insight);
    """

    components.html(_base_html(chart_js, height), height=height, scrolling=False)


def role_donut_chart(role_data: list, total: int = 0, height: int = 380) -> None:
    """Google Charts donut/pie for role breakdown.

    role_data: [{'role_category': str, 'count': int}]
    """
    if not role_data:
        st.info("No role data available")
        return

    def clean(r):
        return (r or "Other").replace("_", " ").title()

    rows = [
        f"['{_esc(clean(r.get('role_category', '')))}', {r.get('count', 0)}]"
        for r in role_data if r.get("count", 0) > 0
    ]
    rows_js = ",\n".join(rows)
    colors_js = ", ".join(f"'{c}'" for c in PALETTE[: len(rows)])

    top_role = _esc(clean(role_data[0].get("role_category", ""))) if role_data else ""
    top_pct = round(role_data[0].get("count", 0) / max(total, 1) * 100) if role_data and total else 0

    chart_js = f"""
      var data = new google.visualization.DataTable();
      data.addColumn('string', 'Role');
      data.addColumn('number', 'Jobs');
      data.addRows([{rows_js}]);

      var options = {{
        title: 'Jobs by Role Category',
        {CHART_STYLE}
        pieHole: 0.55,
        pieSliceTextStyle: {{ fontName: 'Outfit', fontSize: 11, color: 'white' }},
        colors: [{colors_js}],
        legend: {{
          position: 'right', alignment: 'center',
          textStyle: {{ fontName: 'Outfit', fontSize: 12, color: '{TEXT_MUTED}' }},
        }},
        chartArea: {{ left: 20, right: 160, top: 60, bottom: 20, width: '100%', height: '85%' }},
        animation: {{ startup: true, duration: 800, easing: 'out' }},
        width: '100%',
        height: {height - 60},
      }};

      var chart = new google.visualization.PieChart(document.getElementById('chart_div'));
      chart.draw(data, options);

      var insight = document.createElement('div');
      insight.className = 'insight';
      insight.innerHTML = '\\ud83d\\udcca <strong>{top_role}</strong> leads with {top_pct}% of all classified job postings';
      document.querySelector('.chart-container').appendChild(insight);
    """

    components.html(_base_html(chart_js, height), height=height, scrolling=False)


def remote_bar_chart(remote_data: list, total_jobs: int = 0, height: int = 280) -> None:
    """Horizontal bar for remote breakdown with honest coverage warning."""
    if not remote_data:
        st.info("No remote data")
        return

    label_map = {
        "remote":  ("Remote",  "#1D6B48"),
        "hybrid":  ("Hybrid",  "#B45309"),
        "onsite":  ("On-site", "#1E40AF"),
        "on-site": ("On-site", "#1E40AF"),
    }

    rows = []
    colors = []
    total_known = 0
    for r in remote_data:
        rt = (r.get("remote_type") or "").lower()
        if rt in label_map:
            label, color = label_map[rt]
            count = int(r.get("count", 0))
            total_known += count
            pct = round(count / max(total_jobs, 1) * 100)
            rows.append(
                f"['{_esc(label)}', {count}, '{color}', "
                f"'<b>{_esc(label)}</b>: {count:,} jobs ({pct}% of all)']"
            )
            colors.append(f"'{color}'")

    if not rows:
        st.info("No labeled remote type data yet.")
        return

    rows_js = ",\n".join(rows)
    coverage = round(total_known / max(total_jobs, 1) * 100)

    chart_js = f"""
      var data = new google.visualization.DataTable();
      data.addColumn('string', 'Type');
      data.addColumn('number', 'Jobs');
      data.addColumn({{type:'string', role:'style'}});
      data.addColumn({{type:'string', role:'tooltip', p:{{html:true}}}});
      data.addRows([{rows_js}]);

      var options = {{
        title: 'Work Type Distribution',
        {CHART_STYLE}
        bars: 'horizontal',
        legend: {{ position: 'none' }},
        bar: {{ groupWidth: '55%' }},
        chartArea: {{ left: 110, right: 80, top: 70, bottom: 30, width: '100%', height: '80%' }},
        tooltip: {{ isHtml: true }},
        animation: {{ startup: true, duration: 800, easing: 'out' }},
        width: '100%',
        height: {height - 60},
      }};

      var chart = new google.visualization.BarChart(document.getElementById('chart_div'));
      chart.draw(data, options);

      var warning = document.createElement('div');
      warning.className = 'insight';
      warning.style.borderLeft = '3px solid #B45309';
      warning.innerHTML = '\\u26a0\\ufe0f {100 - coverage}% of jobs have no work-type recorded — chart shows partial data only';
      document.querySelector('.chart-container').appendChild(warning);
    """

    components.html(_base_html(chart_js, height), height=height, scrolling=False)


def companies_bar_chart(companies_data: list, height: int = 520) -> None:
    """Horizontal bar chart of top hiring companies."""
    if not companies_data:
        st.info("No company data available")
        return

    # Each company gets a distinct color
    COMPANY_COLORS = [
        "#C8102E",  # FT red
        "#1E40AF",  # deep blue
        "#1D6B48",  # forest green
        "#B45309",  # deep amber
        "#6D28D9",  # deep violet
        "#0C7AB0",  # ocean blue
        "#9A3412",  # burnt orange
        "#1C1917",  # deep ink
        "#065F46",  # dark green
        "#1E3A5F",  # dark navy
        "#7C2D12",  # dark red
        "#4C1D95",  # dark purple
        "#0F4C75",  # dark blue
        "#134E4A",  # teal
        "#78350F",  # brown
    ]

    rows = []
    for i, c in enumerate(companies_data[:15]):
        name = _esc(c.get('name', ''))
        jobs = int(c.get('job_count', 0))
        sal = int(c.get('avg_salary') or 0) // 1000
        color = COMPANY_COLORS[i % len(COMPANY_COLORS)]

        sal_str = f"${sal}k avg salary" if sal > 0 else "Salary not disclosed"

        rows.append(
            f"['{name}', {jobs}, '{color}', "
            f"'<div style=\"padding:8px;font-family:Outfit,sans-serif;\">"
            f"<strong style=\"font-size:14px;color:#1C1917;\">{name}</strong><br>"
            f"<span style=\"color:#1D6B48;font-weight:700;"
            f"font-family:DM Mono,monospace;font-size:13px;\">"
            f"{jobs:,} open roles</span><br>"
            f"<span style=\"color:#78716C;font-size:12px;\">{sal_str}</span>"
            f"</div>']"
        )

    rows_js = ',\n'.join(rows)
    top_co = _esc(companies_data[0].get('name', '')) if companies_data else ''
    top_n = companies_data[0].get('job_count', 0) if companies_data else 0

    chart_js = f"""
      var data = new google.visualization.DataTable();
      data.addColumn('string', 'Company');
      data.addColumn('number', 'Open Roles');
      data.addColumn({{type:'string', role:'style'}});
      data.addColumn({{
        type:'string',
        role:'tooltip',
        p:{{html:true}}
      }});
      data.addRows([{rows_js}]);

      var options = {{
        title: 'Top 15 Hiring Companies',
        {CHART_STYLE}
        bars: 'horizontal',
        legend: {{ position: 'none' }},
        bar: {{ groupWidth: '72%' }},
        chartArea: {{
          left: 160, right: 80,
          top: 60, bottom: 30,
          width: '100%', height: '90%'
        }},
        tooltip: {{ isHtml: true }},
        animation: {{
          startup: true,
          duration: 1000,
          easing: 'out'
        }},
        width: '100%',
        height: {height - 60},
      }};

      var chart = new google.visualization.BarChart(
        document.getElementById('chart_div')
      );
      chart.draw(data, options);

      var insight = document.createElement('div');
      insight.className = 'insight';
      insight.innerHTML = '\\ud83c\\udfe2 <strong style="color:#1C1917;">{top_co}</strong> is the top hiring company with <strong style="color:#C8102E;">{top_n:,} open roles</strong>';
      document.querySelector('.chart-container')
        .appendChild(insight);
    """

    components.html(
        _base_html(chart_js, height),
        height=height,
        scrolling=False
    )


def bubble_chart(matrix_data: list, height: int = 480) -> None:
    """Bubble chart: skill demand vs salary."""
    if not matrix_data:
        st.info("No skill matrix data")
        return

    rows = []
    for r in matrix_data[:20]:
        sal = int(r.get("avg_salary") or 0)
        jobs = int(r.get("job_count") or 0)
        name = _esc(r.get("skill", ""))
        if sal <= 0 or jobs <= 0:
            continue
        rows.append(
            f"['{name}', {jobs}, {sal}, '{name}', {max(jobs // 200, 5)}]"
        )

    if not rows:
        st.info("No skill/salary data with valid values.")
        return

    rows_js = ",\n".join(rows)

    chart_js = f"""
      var data = new google.visualization.DataTable();
      data.addColumn('string', 'Skill');
      data.addColumn('number', 'Job Count');
      data.addColumn('number', 'Avg Salary');
      data.addColumn('string', 'Label');
      data.addColumn('number', 'Size');
      data.addRows([{rows_js}]);

      var options = {{
        title: 'Skill Value Matrix \\u2014 Demand vs Salary',
        {CHART_STYLE}
        hAxis: {{
          title: 'Number of Job Postings',
          textStyle: {{ fontName: 'DM Mono', fontSize: 11, color: '{TEXT_MUTED}' }},
          gridlines: {{ color: '{GRID}' }},
        }},
        vAxis: {{
          title: 'Average Salary (USD)',
          format: '$#,###',
          textStyle: {{ fontName: 'DM Mono', fontSize: 11, color: '{TEXT_MUTED}' }},
          gridlines: {{ color: '{GRID}' }},
        }},
        bubble: {{
          textStyle: {{ fontName: 'Outfit', fontSize: 10, color: '{TEXT}' }},
          opacity: 0.8,
        }},
        colorAxis: {{ colors: ['#B45309', '#1E40AF', '#1D6B48'] }},
        legend: {{ position: 'none' }},
        chartArea: {{ left: 80, right: 20, top: 60, bottom: 60, width: '100%', height: '80%' }},
        animation: {{ startup: true, duration: 800, easing: 'out' }},
        width: '100%',
        height: {height - 60},
      }};

      var chart = new google.visualization.BubbleChart(document.getElementById('chart_div'));
      chart.draw(data, options);

      var insight = document.createElement('div');
      insight.className = 'insight';
      insight.innerHTML = '\\ud83d\\udca1 Top right = INVEST NOW: high demand + high salary. Focus your learning there.';
      document.querySelector('.chart-container').appendChild(insight);
    """

    components.html(_base_html(chart_js, height), height=height, scrolling=False)


def timeline_area_chart(timeline_data: list, total_jobs: int = 0, height: int = 320) -> None:
    """Area chart of jobs collected over time."""
    if not timeline_data:
        st.info("Timeline data not available yet")
        return

    import pandas as pd

    df = pd.DataFrame(timeline_data)
    if df.empty:
        st.info("Not enough timeline data")
        return

    df["day"] = pd.to_datetime(df["day"])
    df = df.sort_values("day")
    df["cumulative"] = df["count"].cumsum()

    rows = []
    for _, row in df.iterrows():
        date_str = _esc(row["day"].strftime("%b %d"))
        rows.append(f"['{date_str}', {int(row['cumulative'])}, {int(row['count'])}]")

    rows_js = ",\n".join(rows)

    chart_js = f"""
      var data = new google.visualization.DataTable();
      data.addColumn('string', 'Date');
      data.addColumn('number', 'Total Jobs');
      data.addColumn('number', 'New Today');
      data.addRows([{rows_js}]);

      var options = {{
        title: 'Jobs Collected \\u2014 Last 30 Days',
        {CHART_STYLE}
        seriesType: 'area',
        series: {{
          0: {{ color: '#1E40AF', lineWidth: 2, areaOpacity: 0.1, type: 'area' }},
          1: {{ color: '#1D6B48', lineWidth: 0, type: 'bars' }},
        }},
        isStacked: false,
        legend: {{
          position: 'top', alignment: 'end',
          textStyle: {{ fontName: 'Outfit', fontSize: 12, color: '{TEXT_MUTED}' }},
        }},
        chartArea: {{ left: 70, right: 20, top: 60, bottom: 50, width: '100%', height: '78%' }},
        animation: {{ startup: true, duration: 1000, easing: 'out' }},
        width: '100%',
        height: {height - 60},
      }};

      var chart = new google.visualization.ComboChart(document.getElementById('chart_div'));
      chart.draw(data, options);

      var insight = document.createElement('div');
      insight.className = 'insight';
      insight.innerHTML = '\\ud83d\\udcc8 Total: <strong>{total_jobs:,} jobs</strong> collected and AI-analyzed';
      document.querySelector('.chart-container').appendChild(insight);
    """

    components.html(_base_html(chart_js, height), height=height, scrolling=False)


def gauge_chart(value: int, label: str, min_val: int = 0, max_val: int = 100,
                height: int = 200) -> None:
    """Google Gauge chart for match scores."""
    chart_js = f"""
      var data = google.visualization.arrayToDataTable([
        ['Label', 'Value'],
        ['{_esc(label)}', {value}],
      ]);

      var options = {{
        width: '100%',
        height: {height - 20},
        redFrom: 0, redTo: 30,
        yellowFrom: 30, yellowTo: 60,
        greenFrom: 60, greenTo: 100,
        minorTicks: 5,
        majorTicks: ['0', '25', '50', '75', '100'],
        animation: {{ startup: true, duration: 1000, easing: 'out' }},
      }};

      var chart = new google.visualization.Gauge(document.getElementById('chart_div'));
      chart.draw(data, options);
    """

    components.html(_base_html(chart_js, height), height=height, scrolling=False)
