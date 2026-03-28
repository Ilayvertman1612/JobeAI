"""
All analytics queries — single source of truth for every data read.
"""

import pandas as pd
from sqlalchemy import text

from jobeai.db.session import get_engine


def _conn():
    return get_engine().connect()


# ─── Overview ────────────────────────────────────────────────────────────────

def overview_metrics() -> dict:
    sql = text("""
        SELECT
            COUNT(j.id)                                          AS total_jobs,
            COUNT(DISTINCT c.id)                                 AS total_companies,
            COUNT(j.id) FILTER (WHERE c.country = 'US')         AS us_jobs,
            COUNT(j.id) FILTER (WHERE c.country = 'GB')         AS uk_jobs,
            COUNT(j.id) FILTER (
                WHERE (j.salary_min IS NOT NULL AND j.salary_min > 0)
                   OR (j.salary_max IS NOT NULL AND j.salary_max > 0)
            )                                                    AS jobs_with_salary,
            COUNT(j.id) FILTER (WHERE j.remote_type = 'remote') AS remote_jobs
        FROM jobs j
        JOIN companies c ON j.company_id = c.id
    """)
    with _conn() as conn:
        row = conn.execute(sql).mappings().one()
    return dict(row)


def jobs_over_time(days: int = 30) -> pd.DataFrame:
    """Daily new job count for the last N days — powers the trend chart.
    Returns an empty DataFrame if collected_at column is not yet present."""
    raw = text(f"""
        SELECT
            DATE(collected_at AT TIME ZONE 'UTC') AS day,
            COUNT(*)                               AS new_jobs
        FROM jobs
        WHERE collected_at >= NOW() - INTERVAL '{int(days)} days'
        GROUP BY day
        ORDER BY day ASC
    """)
    try:
        with _conn() as conn:
            return pd.read_sql(raw, conn)
    except Exception:
        return pd.DataFrame(columns=["day", "new_jobs"])


def last_collection_time() -> str:
    try:
        sql = text("SELECT MAX(collected_at) AS last_run FROM jobs")
        with _conn() as conn:
            result = conn.execute(sql).scalar()
        if result is None:
            return "never"
        return result.strftime("%b %d, %H:%M UTC")
    except Exception:
        return "unknown"


def top_titles(limit: int = 15) -> pd.DataFrame:
    sql = text("""
        SELECT title, COUNT(*) AS count
        FROM jobs
        GROUP BY title
        ORDER BY count DESC
        LIMIT :limit
    """)
    with _conn() as conn:
        return pd.read_sql(sql, conn, params={"limit": limit})


def top_companies(limit: int = 10) -> pd.DataFrame:
    sql = text("""
        SELECT c.name, COUNT(*) AS job_count
        FROM jobs j
        JOIN companies c ON j.company_id = c.id
        GROUP BY c.name
        ORDER BY job_count DESC
        LIMIT :limit
    """)
    with _conn() as conn:
        return pd.read_sql(sql, conn, params={"limit": limit})


def top_locations(limit: int = 10) -> pd.DataFrame:
    sql = text("""
        SELECT location, COUNT(*) AS count
        FROM jobs
        WHERE location IS NOT NULL AND location != ''
        GROUP BY location
        ORDER BY count DESC
        LIMIT :limit
    """)
    with _conn() as conn:
        return pd.read_sql(sql, conn, params={"limit": limit})


# ─── Salary ──────────────────────────────────────────────────────────────────

def salary_by_title(min_postings: int = 2, limit: int = 15) -> pd.DataFrame:
    sql = text("""
        SELECT
            title,
            ROUND(AVG(COALESCE(salary_min, salary_max)))  AS avg_min,
            ROUND(AVG(COALESCE(salary_max, salary_min)))  AS avg_max,
            ROUND(AVG(
                (COALESCE(salary_min, salary_max) + COALESCE(salary_max, salary_min)) / 2.0
            ))                                            AS avg_mid,
            COUNT(*)                                      AS postings
        FROM jobs
        WHERE (salary_min IS NOT NULL AND salary_min > 0)
           OR (salary_max IS NOT NULL AND salary_max > 0)
        GROUP BY title
        HAVING COUNT(*) >= :min_postings
        ORDER BY avg_max DESC
        LIMIT :limit
    """)
    with _conn() as conn:
        return pd.read_sql(sql, conn, params={"min_postings": min_postings, "limit": limit})


def salary_by_country() -> pd.DataFrame:
    sql = text("""
        SELECT
            c.country,
            ROUND(AVG(j.salary_min)) AS avg_min,
            ROUND(AVG(j.salary_max)) AS avg_max,
            COUNT(*)                 AS postings
        FROM jobs j
        JOIN companies c ON j.company_id = c.id
        WHERE j.salary_min IS NOT NULL AND j.salary_min > 0
        GROUP BY c.country
        ORDER BY avg_max DESC
    """)
    with _conn() as conn:
        return pd.read_sql(sql, conn)


def salary_histogram() -> pd.DataFrame:
    """Midpoint salaries for histogram — shows distribution shape."""
    sql = text("""
        SELECT ROUND((salary_min + salary_max) / 2 / 10000.0) * 10000 AS bucket,
               COUNT(*) AS count
        FROM jobs
        WHERE salary_min IS NOT NULL AND salary_min > 0
          AND salary_max IS NOT NULL AND salary_max > 0
        GROUP BY bucket
        ORDER BY bucket
    """)
    with _conn() as conn:
        return pd.read_sql(sql, conn)


# ─── Skills ──────────────────────────────────────────────────────────────────

def top_skills(limit: int = 20) -> pd.DataFrame:
    sql = text("""
        SELECT s.name AS skill, s.category, COUNT(*) AS job_count
        FROM job_skills js
        JOIN skills s ON js.skill_id = s.id
        GROUP BY s.name, s.category
        ORDER BY job_count DESC
        LIMIT :limit
    """)
    with _conn() as conn:
        return pd.read_sql(sql, conn, params={"limit": limit})


def skills_by_category() -> pd.DataFrame:
    sql = text("""
        SELECT s.category, COUNT(*) AS job_count
        FROM job_skills js
        JOIN skills s ON js.skill_id = s.id
        GROUP BY s.category
        ORDER BY job_count DESC
    """)
    with _conn() as conn:
        return pd.read_sql(sql, conn)


def skills_vs_salary(limit: int = 15) -> pd.DataFrame:
    sql = text("""
        SELECT
            s.name       AS skill,
            s.category,
            ROUND(AVG((j.salary_min + j.salary_max) / 2)) AS avg_salary,
            COUNT(*)     AS job_count
        FROM job_skills js
        JOIN skills s ON js.skill_id = s.id
        JOIN jobs   j ON js.job_id   = j.id
        WHERE j.salary_min IS NOT NULL AND j.salary_min > 0
          AND j.salary_max IS NOT NULL AND j.salary_max > 0
        GROUP BY s.name, s.category
        HAVING COUNT(*) >= 3
        ORDER BY avg_salary DESC
        LIMIT :limit
    """)
    with _conn() as conn:
        return pd.read_sql(sql, conn, params={"limit": limit})


def seniority_breakdown() -> pd.DataFrame:
    sql = text("""
        SELECT
            COALESCE(seniority, 'unspecified') AS seniority,
            COUNT(*) AS count
        FROM jobs
        GROUP BY seniority
        ORDER BY count DESC
    """)
    with _conn() as conn:
        return pd.read_sql(sql, conn)


def remote_breakdown() -> pd.DataFrame:
    sql = text("""
        SELECT
            COALESCE(remote_type, 'unspecified') AS remote_type,
            COUNT(*) AS count
        FROM jobs
        GROUP BY remote_type
        ORDER BY count DESC
    """)
    with _conn() as conn:
        return pd.read_sql(sql, conn)


# ─── Role Category ───────────────────────────────────────────────────────────

def salary_by_category(min_postings: int = 2) -> pd.DataFrame:
    """Average salary per role_category — requires AI extraction to be run first."""
    sql = text("""
        SELECT
            role_category,
            ROUND(AVG(salary_min))                        AS avg_min,
            ROUND(AVG(salary_max))                        AS avg_max,
            ROUND(AVG((salary_min + salary_max) / 2))     AS avg_mid,
            COUNT(*)                                       AS postings
        FROM jobs
        WHERE role_category IS NOT NULL
          AND salary_min IS NOT NULL AND salary_min > 0
          AND salary_max IS NOT NULL AND salary_max > 0
        GROUP BY role_category
        HAVING COUNT(*) >= :min_postings
        ORDER BY avg_max DESC
    """)
    with _conn() as conn:
        return pd.read_sql(sql, conn, params={"min_postings": min_postings})


def top_skills_for_role(role_category: str, limit: int = 20) -> pd.DataFrame:
    """
    Top skills for a given role_category, ranked by how many jobs mention them.
    Uses the job_skills link table (regex-extracted skills) joined to jobs that
    have been AI-categorised into this role bucket.
    Falls back to all jobs when role_category is 'all'.
    """
    if role_category == "all":
        sql = text("""
            SELECT s.name AS skill, s.category, COUNT(*) AS job_count
            FROM job_skills js
            JOIN skills s ON js.skill_id = s.id
            GROUP BY s.name, s.category
            ORDER BY job_count DESC
            LIMIT :limit
        """)
        params: dict = {"limit": limit}
    else:
        sql = text("""
            SELECT s.name AS skill, s.category, COUNT(*) AS job_count
            FROM job_skills js
            JOIN skills   s ON js.skill_id = s.id
            JOIN jobs     j ON js.job_id   = j.id
            WHERE j.role_category = :role
            GROUP BY s.name, s.category
            ORDER BY job_count DESC
            LIMIT :limit
        """)
        params = {"role": role_category, "limit": limit}

    with _conn() as conn:
        return pd.read_sql(sql, conn, params=params)


def role_category_breakdown() -> pd.DataFrame:
    """Job counts per inferred role_category — uses AI category when available,
    falls back to title keyword matching so charts work before AI extraction."""
    sql = text(f"""
        SELECT
            {_ROLE_CASE} AS role_category,
            COUNT(*) AS count
        FROM jobs j
        GROUP BY 1
        ORDER BY count DESC
    """)
    with _conn() as conn:
        return pd.read_sql(sql, conn)


# ─── Companies ───────────────────────────────────────────────────────────────

def company_details(limit: int = 15) -> pd.DataFrame:
    """Company rankings with job count, avg salary, and remote %."""
    sql = text("""
        SELECT
            c.name,
            c.country,
            COUNT(j.id)                                                    AS job_count,
            ROUND(AVG((j.salary_min + j.salary_max) / 2))                 AS avg_salary,
            COUNT(j.id) FILTER (WHERE j.remote_type = 'remote')           AS remote_count,
            ROUND(
                COUNT(j.id) FILTER (WHERE j.remote_type IN ('remote','hybrid'))
                * 100.0 / NULLIF(COUNT(j.id), 0)
            )                                                              AS remote_pct
        FROM companies c
        JOIN jobs j ON j.company_id = c.id
        GROUP BY c.id, c.name, c.country
        ORDER BY job_count DESC
        LIMIT :limit
    """)
    with _conn() as conn:
        return pd.read_sql(sql, conn, params={"limit": limit})


# ─── Latest jobs ─────────────────────────────────────────────────────────────

def latest_jobs(limit: int = 5) -> pd.DataFrame:
    """Most recently collected jobs — powers the Latest Feed widget."""
    sql = text("""
        SELECT
            j.id,
            j.title,
            c.name        AS company,
            j.location,
            j.salary_min,
            j.salary_max,
            j.remote_type,
            c.country,
            j.source_url,
            j.collected_at
        FROM jobs j
        JOIN companies c ON j.company_id = c.id
        ORDER BY j.collected_at DESC NULLS LAST, j.id DESC
        LIMIT :limit
    """)
    with _conn() as conn:
        return pd.read_sql(sql, conn, params={"limit": limit})


# ─── Trends ──────────────────────────────────────────────────────────────────

def salary_vs_skill_count(limit: int = 500) -> pd.DataFrame:
    """Per-job: salary_max vs number of skills listed — for scatter chart."""
    sql = text("""
        SELECT
            j.id,
            j.title,
            j.salary_max,
            COALESCE(j.role_category, 'other') AS role_category,
            COUNT(js.skill_id)                 AS skill_count
        FROM jobs j
        LEFT JOIN job_skills js ON j.id = js.job_id
        WHERE j.salary_max IS NOT NULL AND j.salary_max > 0
        GROUP BY j.id, j.title, j.salary_max, j.role_category
        HAVING COUNT(js.skill_id) > 0
        ORDER BY j.salary_max DESC
        LIMIT :limit
    """)
    with _conn() as conn:
        return pd.read_sql(sql, conn, params={"limit": limit})


def remote_by_country() -> pd.DataFrame:
    """Remote/hybrid/onsite breakdown per country (top 2 countries, min 10 jobs each)."""
    sql = text("""
        WITH top_countries AS (
            SELECT c.country
            FROM companies c
            JOIN jobs j ON j.company_id = c.id
            WHERE c.country IS NOT NULL AND c.country NOT IN ('WORLDWIDE', '')
            GROUP BY c.country
            HAVING COUNT(j.id) >= 10
            ORDER BY COUNT(j.id) DESC
            LIMIT 2
        )
        SELECT
            c.country,
            COALESCE(j.remote_type, 'unspecified') AS remote_type,
            COUNT(*)                                AS count
        FROM jobs j
        JOIN companies c ON j.company_id = c.id
        WHERE c.country IN (SELECT country FROM top_countries)
        GROUP BY c.country, j.remote_type
        ORDER BY c.country, count DESC
    """)
    with _conn() as conn:
        return pd.read_sql(sql, conn)


_ROLE_CASE = """\
CASE
    WHEN j.role_category IS NOT NULL AND j.role_category <> 'unclassified'
        THEN j.role_category
    WHEN j.title ILIKE '%machine learning%' OR j.title ILIKE '% ai %'
      OR j.title ILIKE '%deep learning%' OR j.title ILIKE '%llm%'
        THEN 'ai_ml'
    WHEN j.title ILIKE '%data scientist%' OR j.title ILIKE '%data analyst%'
      OR j.title ILIKE '%analytics%'
        THEN 'data'
    WHEN j.title ILIKE '%data engineer%' OR j.title ILIKE '%etl%'
        THEN 'data'
    WHEN j.title ILIKE '%devops%' OR j.title ILIKE '%cloud engineer%'
      OR j.title ILIKE '%platform engineer%' OR j.title ILIKE '%infrastructure%'
      OR j.title ILIKE '%sre%' OR j.title ILIKE '%site reliability%'
        THEN 'devops'
    WHEN j.title ILIKE '%security%' OR j.title ILIKE '%cyber%'
      OR j.title ILIKE '%penetration%'
        THEN 'security'
    WHEN j.title ILIKE '%product manager%' OR j.title ILIKE '%product owner%'
      OR j.title ILIKE '%product lead%'
        THEN 'product'
    ELSE 'software_engineering'
END"""


def role_demand_by_country() -> pd.DataFrame:
    """Role category counts split by top 2 countries (min 10 jobs each).

    Uses title-based role inference as a fallback before AI extraction runs.
    The top-countries CTE is dynamic so the chart auto-populates when GB data arrives.
    """
    sql = text(f"""
        WITH top_countries AS (
            SELECT c.country
            FROM companies c
            JOIN jobs j ON j.company_id = c.id
            WHERE c.country IS NOT NULL AND c.country NOT IN ('WORLDWIDE', '')
            GROUP BY c.country
            HAVING COUNT(j.id) >= 10
            ORDER BY COUNT(j.id) DESC
            LIMIT 2
        )
        SELECT
            {_ROLE_CASE} AS role_category,
            c.country,
            COUNT(*) AS count
        FROM jobs j
        JOIN companies c ON j.company_id = c.id
        WHERE c.country IN (SELECT country FROM top_countries)
        GROUP BY 1, c.country
        ORDER BY count DESC
    """)
    with _conn() as conn:
        return pd.read_sql(sql, conn)


# ─── Browse ──────────────────────────────────────────────────────────────────

def skills_count() -> int:
    """Total number of distinct skills in the skills table."""
    with _conn() as conn:
        return int(conn.execute(text("SELECT COUNT(*) FROM skills")).scalar() or 0)


def extraction_progress() -> dict:
    """Returns total / done / pending counts for AI extraction status."""
    sql = text("""
        SELECT
            COUNT(*)                                                  AS total,
            COUNT(*) FILTER (WHERE extraction_status = 'done')       AS done,
            COUNT(*) FILTER (WHERE extraction_status = 'pending')    AS pending,
            COUNT(*) FILTER (WHERE extraction_status = 'failed')     AS failed
        FROM jobs
    """)
    with _conn() as conn:
        row = conn.execute(sql).mappings().one()
    return dict(row)


def get_jobs_filtered(
    search: str = "",
    country: str = "",
    remote_type: str = "",
    seniority: str = "",
    salary_filter: str = "",
    sort_by: str = "newest",
    page: int = 1,
    page_size: int = 25,
) -> "tuple[pd.DataFrame, int]":
    """Server-side filtered job query.  Returns (page_df, total_count)."""
    conditions: list[str] = []
    params: dict = {}

    if search and search.strip():
        conditions.append(
            "(j.title ILIKE :search OR c.name ILIKE :search "
            "OR j.location ILIKE :search OR j.description ILIKE :search)"
        )
        params["search"] = f"%{search.strip()}%"

    if country and country not in ("", "All countries"):
        conditions.append("c.country = :country")
        params["country"] = country

    if remote_type and remote_type not in ("", "All types"):
        conditions.append("j.remote_type = :remote_type")
        params["remote_type"] = remote_type

    if seniority and seniority not in ("", "All seniority"):
        conditions.append("j.seniority = :seniority")
        params["seniority"] = seniority

    if salary_filter == "Under $80k":
        conditions.append("j.salary_min IS NOT NULL AND j.salary_min > 0 AND j.salary_min < 80000")
    elif salary_filter in ("$80k \u2013 $120k", "$80k - $120k"):
        conditions.append("j.salary_min >= 80000 AND j.salary_min < 120000")
    elif salary_filter in ("$120k \u2013 $160k", "$120k - $160k"):
        conditions.append("j.salary_min >= 120000 AND j.salary_min < 160000")
    elif salary_filter == "$160k+":
        conditions.append("j.salary_min >= 160000")

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    _ORDER = {
        "newest":      "j.id DESC",
        "salary_high": "COALESCE(j.salary_max, j.salary_min) DESC NULLS LAST",
        "salary_low":  "COALESCE(j.salary_min, j.salary_max) ASC NULLS LAST",
    }
    order = _ORDER.get(sort_by, "j.id DESC")

    count_sql = text(f"SELECT COUNT(*) FROM jobs j JOIN companies c ON j.company_id = c.id {where}")

    data_sql = text(f"""
        SELECT
            j.id, j.title, c.name AS company, j.location,
            j.salary_min, j.salary_max, j.description,
            j.remote_type, j.seniority, c.country, j.source_url
        FROM jobs j
        JOIN companies c ON j.company_id = c.id
        {where}
        ORDER BY {order}
        LIMIT :limit OFFSET :offset
    """)

    page_params = dict(params)
    page_params["limit"]  = page_size
    page_params["offset"] = (max(page, 1) - 1) * page_size

    with _conn() as conn:
        total = int(conn.execute(count_sql, params).scalar() or 0)
        df    = pd.read_sql(data_sql, conn, params=page_params)

    return df, total


def browse_jobs(limit: int = 2000) -> pd.DataFrame:
    sql = text("""
        SELECT
            j.id,
            j.title,
            c.name        AS company,
            j.location,
            j.salary_min,
            j.salary_max,
            j.description,
            j.remote_type,
            j.seniority,
            c.country,
            j.source_url
        FROM jobs j
        JOIN companies c ON j.company_id = c.id
        ORDER BY j.id DESC
        LIMIT :limit
    """)
    with _conn() as conn:
        return pd.read_sql(sql, conn, params={"limit": limit})


def jobs_for_matching(limit: int = 300) -> pd.DataFrame:
    """Recent jobs with their tagged skills — used by the Career Coach."""
    sql = text("""
        SELECT
            j.id,
            j.title,
            j.location,
            j.source_url,
            j.salary_min,
            j.salary_max,
            j.remote_type,
            j.seniority,
            c.name    AS company_name,
            c.country,
            STRING_AGG(s.name, ',') AS skills_csv
        FROM jobs j
        JOIN companies c  ON j.company_id = c.id
        LEFT JOIN job_skills js ON js.job_id  = j.id
        LEFT JOIN skills s      ON s.id = js.skill_id
        GROUP BY j.id, c.name, c.country
        ORDER BY j.collected_at DESC NULLS LAST
        LIMIT :limit
    """)
    with _conn() as conn:
        df = pd.read_sql(sql, conn, params={"limit": limit})
    df["skills_list"] = df["skills_csv"].apply(
        lambda x: [s.strip() for s in x.split(",") if s.strip()]
        if isinstance(x, str) else []
    )
    return df


# ─── REST API queries ─────────────────────────────────────────────────────────

def trending_skills(role: str | None = None, limit: int = 20) -> pd.DataFrame:
    """
    Top skills with this-week vs last-week job counts for trend direction.

    Joins job_skills → jobs via collected_at to determine the week windows.
    Filter by role_category when `role` is given (requires AI extraction).
    """
    role_filter = "AND j.role_category = :role" if role else ""
    params: dict = {"limit": limit}
    if role:
        params["role"] = role

    sql = text(f"""
        SELECT
            s.name                                                    AS skill,
            s.category,
            COUNT(*) FILTER (
                WHERE j.collected_at >= NOW() - INTERVAL '7 days'
            )                                                         AS this_week,
            COUNT(*) FILTER (
                WHERE j.collected_at >= NOW() - INTERVAL '14 days'
                  AND j.collected_at <  NOW() - INTERVAL '7 days'
            )                                                         AS last_week,
            COUNT(*)                                                  AS total
        FROM job_skills js
        JOIN skills s ON js.skill_id = s.id
        JOIN jobs   j ON js.job_id   = j.id
        WHERE 1=1 {role_filter}
        GROUP BY s.name, s.category
        ORDER BY this_week DESC, total DESC
        LIMIT :limit
    """)
    with _conn() as conn:
        return pd.read_sql(sql, conn, params=params)


def salary_analytics(
    role: str | None = None,
    location: str | None = None,
    seniority: str | None = None,
) -> pd.DataFrame:
    """Salary statistics with optional role / location / seniority filters."""
    conditions = [
        "j.salary_min IS NOT NULL AND j.salary_min > 0",
        "j.salary_max IS NOT NULL AND j.salary_max > 0",
    ]
    params: dict = {}

    if role:
        conditions.append("j.role_category = :role")
        params["role"] = role
    if location:
        conditions.append("j.location ILIKE :location")
        params["location"] = f"%{location}%"
    if seniority:
        conditions.append("j.seniority = :seniority")
        params["seniority"] = seniority

    where = "WHERE " + " AND ".join(conditions)
    sql = text(f"""
        SELECT
            j.title,
            c.country,
            j.seniority,
            ROUND(AVG(j.salary_min))                      AS avg_min,
            ROUND(AVG(j.salary_max))                      AS avg_max,
            ROUND(AVG((j.salary_min + j.salary_max)/2.0)) AS avg_mid,
            COUNT(*)                                       AS sample_size
        FROM jobs j
        JOIN companies c ON j.company_id = c.id
        {where}
        GROUP BY j.title, c.country, j.seniority
        HAVING COUNT(*) >= 1
        ORDER BY avg_max DESC NULLS LAST
        LIMIT 50
    """)
    with _conn() as conn:
        return pd.read_sql(sql, conn, params=params)


def locations_heatmap(limit: int = 15) -> pd.DataFrame:
    """Job count, remote ratio, and avg salary by location — top N cities."""
    sql = text("""
        SELECT
            j.location,
            COUNT(*)                                                         AS job_count,
            COUNT(*) FILTER (WHERE j.remote_type = 'remote')                AS remote_count,
            COUNT(*) FILTER (WHERE j.remote_type IN ('remote', 'hybrid'))   AS flexible_count,
            ROUND(
                COUNT(*) FILTER (WHERE j.remote_type = 'remote')
                * 100.0 / NULLIF(COUNT(*), 0)
            )                                                                AS remote_pct,
            ROUND(AVG(
                CASE WHEN j.salary_min > 0 AND j.salary_max > 0
                     THEN (j.salary_min + j.salary_max) / 2.0 END
            ))                                                               AS avg_salary
        FROM jobs j
        WHERE j.location IS NOT NULL
          AND j.location <> ''
          AND j.location NOT ILIKE 'remote%'
        GROUP BY j.location
        ORDER BY job_count DESC
        LIMIT :limit
    """)
    with _conn() as conn:
        return pd.read_sql(sql, conn, params={"limit": limit})


def jobs_freshness() -> pd.DataFrame:
    """Ingestion stats broken down by source — last 24h / 7d / 30d counts."""
    sql = text("""
        SELECT
            source,
            COUNT(*) FILTER (WHERE collected_at >= NOW() - INTERVAL '24 hours') AS last_24h,
            COUNT(*) FILTER (WHERE collected_at >= NOW() - INTERVAL '7 days')   AS last_7d,
            COUNT(*) FILTER (WHERE collected_at >= NOW() - INTERVAL '30 days')  AS last_30d,
            COUNT(*)                                                             AS total
        FROM jobs
        GROUP BY source
        ORDER BY total DESC
    """)
    with _conn() as conn:
        return pd.read_sql(sql, conn)


def job_by_id(job_id: int) -> dict | None:
    """Full job detail by primary key.  Returns None if not found."""
    sql = text("""
        SELECT
            j.id,            j.title,        j.location,
            j.description,   j.salary_min,   j.salary_max,
            j.remote_type,   j.seniority,    j.source,
            j.source_url,    j.collected_at, j.posted_date,
            j.extracted_skills, j.extracted_tools, j.role_category,
            c.name AS company, c.country
        FROM jobs j
        JOIN companies c ON j.company_id = c.id
        WHERE j.id = :job_id
    """)
    with _conn() as conn:
        row = conn.execute(sql, {"job_id": job_id}).mappings().first()
    if row is None:
        return None
    return dict(row)
