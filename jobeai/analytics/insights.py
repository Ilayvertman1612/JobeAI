"""
Narrative insight engine — turns raw query results into human-readable signals.

Each function returns a list of dicts ready to be rendered as insight cards:
    {
        "icon":     str,   # emoji
        "label":    str,   # small-caps badge (e.g. "Market Pulse")
        "headline": str,   # bold main statement
        "body":     str,   # supporting detail
        "accent":   str,   # hex color
        "soft":     str,   # translucent version for card bg
    }
"""

from jobeai.dashboard.theme import (
    AMBER, AMBER_SOFT, CYAN, CYAN_SOFT, GREEN, GREEN_SOFT,
    INDIGO, INDIGO_SOFT, PURPLE, PURPLE_SOFT, ROSE, ROSE_SOFT,
)


def market_insights(
    metrics: dict,
    titles_df,
    companies_df,
    salaries_df=None,
) -> list[dict]:
    """
    Generate up to 4 narrative insight cards from current market data.
    Degrades gracefully when data is sparse.
    """
    cards = []
    total = max(metrics.get("total_jobs", 0), 1)

    # ── 1. Dominant role ──────────────────────────────────────────────────────
    if not titles_df.empty:
        top = titles_df.iloc[0]
        pct = round(top["count"] / total * 100)
        runner_up = (
            f" — ahead of {titles_df.iloc[1]['title']}"
            if len(titles_df) > 1 else ""
        )
        cards.append({
            "icon":     "🔥",
            "label":    "Most In-Demand Role",
            "headline": str(top["title"]),
            "body":     f"{top['count']:,} open positions · {pct}% of the market{runner_up}",
            "accent":   INDIGO,
            "soft":     INDIGO_SOFT,
        })

    # ── 2. Top recruiter ──────────────────────────────────────────────────────
    if not companies_df.empty:
        top = companies_df.iloc[0]
        total_cos = metrics.get("total_companies", 1)
        cards.append({
            "icon":     "🏢",
            "label":    "Most Active Recruiter",
            "headline": str(top["name"]),
            "body":     (
                f"{top['job_count']:,} open roles tracked · "
                f"1 of {total_cos:,} companies hiring"
            ),
            "accent":   GREEN,
            "soft":     GREEN_SOFT,
        })

    # ── 3. Salary signal ──────────────────────────────────────────────────────
    jobs_with_salary = metrics.get("jobs_with_salary", 0)
    if jobs_with_salary > 0 and salaries_df is not None and not salaries_df.empty:
        top_role  = salaries_df.iloc[0]
        pct       = round(jobs_with_salary / total * 100)
        top_max   = int(top_role.get("avg_max", 0))
        cards.append({
            "icon":     "💰",
            "label":    "Salary Intelligence",
            "headline": f"${top_max:,} avg ceiling",
            "body":     (
                f"{top_role['title']} commands the highest pay · "
                f"{pct}% of postings disclose salary ({jobs_with_salary:,} jobs)"
            ),
            "accent":   AMBER,
            "soft":     AMBER_SOFT,
        })
    elif jobs_with_salary == 0:
        # No salary data yet — surface a transparency insight instead
        cards.append({
            "icon":     "💰",
            "label":    "Salary Transparency",
            "headline": "0% salary disclosure",
            "body":     (
                "None of the current postings include salary data. "
                "Run the pipeline more to collect richer listings."
            ),
            "accent":   AMBER,
            "soft":     AMBER_SOFT,
        })

    # ── 4. Remote / geography signal ─────────────────────────────────────────
    remote_jobs = metrics.get("remote_jobs", 0)
    us_jobs     = metrics.get("us_jobs", 0)
    uk_jobs     = metrics.get("uk_jobs", 0)

    if remote_jobs > 0:
        pct = round(remote_jobs / total * 100)
        cards.append({
            "icon":     "🌐",
            "label":    "Remote Work Signal",
            "headline": f"{pct}% fully remote",
            "body":     (
                f"{remote_jobs:,} remote-friendly positions · "
                f"🇺🇸 {us_jobs:,} US · 🇬🇧 {uk_jobs:,} UK"
            ),
            "accent":   CYAN,
            "soft":     CYAN_SOFT,
        })
    else:
        # No remote data — show geo split instead
        us_pct = round(us_jobs / total * 100)
        cards.append({
            "icon":     "🌍",
            "label":    "Geographic Split",
            "headline": f"🇺🇸 {us_pct}% US-based",
            "body":     (
                f"{us_jobs:,} US · {uk_jobs:,} UK · "
                f"{total - us_jobs - uk_jobs:,} other markets"
            ),
            "accent":   CYAN,
            "soft":     CYAN_SOFT,
        })

    return cards[:4]  # max 4 cards in the row
