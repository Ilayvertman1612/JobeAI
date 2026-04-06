"""
All analytics queries — single source of truth for every data read.
"""

import time
import pandas as pd
from sqlalchemy import text

from jobeai.db.session import get_engine, get_session

# ── In-process query cache (TTL-based, works outside Streamlit context) ────────
_cache: dict = {}
_cache_ts: dict = {}


def cached(ttl: int = 300):
    """Decorator: cache function result in-process for `ttl` seconds.

    Key includes function name + all args/kwargs so parameterised calls
    each get their own slot.  Thread-safe in CPython (GIL protects dict ops).
    """
    def decorator(fn):
        def wrapper(*args, **kwargs):
            key = f"{fn.__name__}:{args}:{sorted(kwargs.items())}"
            now = time.monotonic()
            if key in _cache and now - _cache_ts.get(key, 0) < ttl:
                return _cache[key]
            result = fn(*args, **kwargs)
            _cache[key] = result
            _cache_ts[key] = now
            return result
        wrapper.__name__ = fn.__name__
        wrapper.__doc__  = fn.__doc__
        return wrapper
    return decorator


def _conn():
    return get_engine().connect()


# ─── Overview ────────────────────────────────────────────────────────────────

@cached(ttl=60)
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


@cached(ttl=300)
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


@cached(ttl=60)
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


@cached(ttl=300)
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


@cached(ttl=300)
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


@cached(ttl=300)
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

@cached(ttl=300)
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


@cached(ttl=300)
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


@cached(ttl=300)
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
@cached(ttl=300)
def get_skill_salary_impact(limit=20):
    with get_session() as session:
        try:
            result = session.execute(text("""
                SELECT s.name as skill,
                    COUNT(DISTINCT js.job_id) as job_count,
                    ROUND(AVG((j.salary_min + j.salary_max) / 2)) as avg_salary
                FROM skills s
                JOIN job_skills js ON s.id = js.skill_id
                JOIN jobs j ON js.job_id = j.id
                WHERE j.salary_min > 0 
                  AND j.salary_max > 0
                  AND j.salary_min < j.salary_max
                GROUP BY s.name
                HAVING COUNT(DISTINCT js.job_id) >= 10
                ORDER BY avg_salary DESC
                LIMIT :limit
            """), {"limit": limit})
            return [dict(r._mapping) for r in result]
        except Exception as e:
            print(f"get_skill_salary_impact error: {e}")
            return []
        
@cached(ttl=300)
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


@cached(ttl=300)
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


@cached(ttl=300)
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


@cached(ttl=300)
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


@cached(ttl=300)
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

@cached(ttl=300)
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


@cached(ttl=300)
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


@cached(ttl=300)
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

@cached(ttl=300)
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

@cached(ttl=60)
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

@cached(ttl=300)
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


@cached(ttl=300)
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


@cached(ttl=300)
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


# ─── Global coverage ─────────────────────────────────────────────────────────

@cached(ttl=300)
def jobs_by_country(limit: int = 30) -> pd.DataFrame:
    """Job count per country — powers the global coverage map/table.
    Only returns valid 2-letter ISO country codes (filters out city names)."""
    sql = text("""
        SELECT
            UPPER(TRIM(c.country))  AS country,
            COUNT(j.id)             AS job_count
        FROM jobs j
        JOIN companies c ON j.company_id = c.id
        WHERE c.country IS NOT NULL
          AND TRIM(c.country) <> ''
          AND c.country NOT IN ('', 'WORLDWIDE', 'REMOTE')
          AND LENGTH(TRIM(c.country)) = 2
          AND UPPER(TRIM(c.country)) ~ '^[A-Z]{2}$'
        GROUP BY UPPER(TRIM(c.country))
        ORDER BY job_count DESC
        LIMIT :limit
    """)
    with _conn() as conn:
        return pd.read_sql(sql, conn, params={"limit": limit})


@cached(ttl=300)
def available_countries() -> list[str]:
    """Sorted list of country codes that have at least 5 jobs — for filter dropdowns."""
    sql = text("""
        SELECT UPPER(c.country) AS country
        FROM companies c
        JOIN jobs j ON j.company_id = c.id
        WHERE c.country IS NOT NULL AND c.country NOT IN ('', 'WORLDWIDE')
        GROUP BY UPPER(c.country)
        HAVING COUNT(j.id) >= 5
        ORDER BY COUNT(j.id) DESC
    """)
    with _conn() as conn:
        rows = conn.execute(sql).fetchall()
    return [r[0] for r in rows]


# ─── Browse ──────────────────────────────────────────────────────────────────

@cached(ttl=300)
def skills_count() -> int:
    """Total number of distinct skills in the skills table."""
    with _conn() as conn:
        return int(conn.execute(text("SELECT COUNT(*) FROM skills")).scalar() or 0)


@cached(ttl=60)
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

    # Salary brackets — thresholds come from settings so they can be changed once
    from jobeai.config.settings import get_settings as _gs
    _b = _gs().salary_brackets  # [0, 80000, 120000, 160000]
    if salary_filter and salary_filter not in ("Any salary", ""):
        if "Under" in salary_filter:
            conditions.append(f"j.salary_min IS NOT NULL AND j.salary_min > 0 AND j.salary_min < {_b[1]}")
        elif salary_filter.endswith("+"):
            conditions.append(f"j.salary_min >= {_b[3]}")
        elif len(_b) >= 4 and str(_b[1] // 1000) in salary_filter and str(_b[2] // 1000) in salary_filter:
            conditions.append(f"j.salary_min >= {_b[1]} AND j.salary_min < {_b[2]}")
        elif len(_b) >= 4 and str(_b[2] // 1000) in salary_filter and str(_b[3] // 1000) in salary_filter:
            conditions.append(f"j.salary_min >= {_b[2]} AND j.salary_min < {_b[3]}")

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
            j.remote_type, j.seniority, c.country, j.source_url,
            j.extracted_skills AS skills,
            j.extraction_status,
            j.collected_at AS scraped_at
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

@cached(ttl=300)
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


@cached(ttl=300)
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


@cached(ttl=300)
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


@cached(ttl=60)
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


# ─── Premium analytics (hero + redesigned pages) ─────────────────────────────

@cached(ttl=300)
def hero_stats() -> dict:
    """Hero section stats — rewritten with CTEs to avoid repeated full-table subqueries."""
    sql = text("""
        WITH top_skill AS (
            SELECT s.name, COUNT(*) AS cnt
            FROM skills s
            JOIN job_skills js ON s.id = js.skill_id
            GROUP BY s.id, s.name
            ORDER BY cnt DESC
            LIMIT 1
        ),
        top_company AS (
            SELECT c.name, COUNT(*) AS cnt
            FROM companies c
            JOIN jobs j ON j.company_id = c.id
            GROUP BY c.id, c.name
            ORDER BY cnt DESC
            LIMIT 1
        ),
        salary_agg AS (
            SELECT
                ROUND(AVG((salary_min + salary_max) / 2.0))                        AS avg_salary,
                ROUND(PERCENTILE_CONT(0.5) WITHIN GROUP
                    (ORDER BY (salary_min + salary_max) / 2.0))                    AS median_salary
            FROM jobs
            WHERE salary_min >= 1000 AND salary_max >= 1000
              AND salary_min < salary_max
              AND salary_max <= 1000000
        )
        SELECT
            (SELECT name FROM top_skill)    AS top_skill,
            (SELECT cnt  FROM top_skill)    AS top_skill_count,
            (SELECT avg_salary    FROM salary_agg) AS avg_salary,
            (SELECT median_salary FROM salary_agg) AS median_salary,
            (SELECT name FROM top_company)  AS top_company,
            (SELECT cnt  FROM top_company)  AS top_company_count
    """)
    try:
        with _conn() as conn:
            row = conn.execute(sql).mappings().one()
        return dict(row)
    except Exception:
        return {}


@cached(ttl=300)
def get_top_skills(limit: int = 20) -> pd.DataFrame:
    """Top skills with mention count and % of total jobs — for bar charts."""
    sql = text("""
        SELECT
            s.name                                                   AS skill,
            s.category,
            COUNT(js.job_id)                                         AS mention_count,
            ROUND(100.0 * COUNT(js.job_id) /
                NULLIF((SELECT COUNT(*) FROM jobs), 0))              AS pct
        FROM skills s
        JOIN job_skills js ON s.id = js.skill_id
        GROUP BY s.id, s.name, s.category
        ORDER BY mention_count DESC
        LIMIT :limit
    """)
    with _conn() as conn:
        return pd.read_sql(sql, conn, params={"limit": limit})


@cached(ttl=300)
def get_salary_by_seniority() -> pd.DataFrame:
    """Salary range by AI-extracted seniority level."""
    sql = text("""
        SELECT
            seniority,
            COUNT(*)                                                        AS job_count,
            ROUND(PERCENTILE_CONT(0.5) WITHIN GROUP
                (ORDER BY (salary_min + salary_max) / 2.0))                AS median_sal,
            ROUND(AVG((salary_min + salary_max) / 2.0))                    AS avg_sal,
            ROUND(MIN(salary_min))                                          AS min_sal,
            ROUND(MAX(salary_max))                                          AS max_sal
        FROM jobs
        WHERE salary_min >= 1000 AND salary_max >= 1000
          AND salary_min < salary_max
          AND salary_max <= 1000000
          AND seniority IS NOT NULL
          AND seniority NOT IN ('unknown', 'unspecified')
        GROUP BY seniority
        HAVING COUNT(*) >= 3
        ORDER BY median_sal DESC
    """)
    with _conn() as conn:
        return pd.read_sql(sql, conn)


@cached(ttl=300)
def get_role_breakdown() -> pd.DataFrame:
    """Job counts per AI-extracted role_category — real data only."""
    sql = text("""
        SELECT
            role_category,
            COUNT(*)                                                  AS count,
            ROUND(100.0 * COUNT(*) /
                NULLIF((SELECT COUNT(*) FROM jobs
                        WHERE role_category IS NOT NULL
                          AND role_category != 'unclassified'), 0))  AS pct
        FROM jobs
        WHERE role_category IS NOT NULL
          AND role_category != 'unclassified'
        GROUP BY role_category
        ORDER BY count DESC
    """)
    with _conn() as conn:
        return pd.read_sql(sql, conn)


# ─── Company Radar ────────────────────────────────────────────────────────────

def company_jobs(company_name: str) -> pd.DataFrame:
    """All jobs for a specific company — migrated from company_profile.py."""
    sql = text("""
        SELECT j.id, j.title, j.location, j.salary_min, j.salary_max,
               j.remote_type, j.seniority, j.source_url, j.role_category,
               j.posted_date, j.collected_at
        FROM jobs j
        JOIN companies c ON j.company_id = c.id
        WHERE c.name = :name
        ORDER BY j.salary_max DESC NULLS LAST, j.collected_at DESC NULLS LAST
    """)
    with _conn() as conn:
        return pd.read_sql(sql, conn, params={"name": company_name})


def company_skills(company_name: str, limit: int = 15) -> pd.DataFrame:
    """Skills required by a company, with % vs total company job count."""
    sql = text("""
        SELECT
            s.name,
            COUNT(js.job_id)                                       AS cnt,
            ROUND(100.0 * COUNT(js.job_id) / NULLIF(
                (SELECT COUNT(*) FROM jobs j2
                 JOIN companies c2 ON j2.company_id = c2.id
                 WHERE c2.name = :name), 0))                       AS pct
        FROM skills s
        JOIN job_skills js ON js.skill_id = s.id
        JOIN jobs j        ON j.id = js.job_id
        JOIN companies c   ON j.company_id = c.id
        WHERE c.name = :name
        GROUP BY s.name
        ORDER BY cnt DESC
        LIMIT :lim
    """)
    with _conn() as conn:
        return pd.read_sql(sql, conn, params={"name": company_name, "lim": limit})


def company_skill_vs_market(company_name: str, limit: int = 12) -> pd.DataFrame:
    """
    Company skill demand vs market baseline.
    Returns: skill, company_pct, market_pct, delta
    delta > 0 = company over-indexes on this skill vs the market.
    """
    sql = text("""
        WITH company_total AS (
            SELECT COUNT(*) AS n
            FROM jobs j JOIN companies c ON j.company_id = c.id
            WHERE c.name = :name
        ),
        total_jobs AS (SELECT COUNT(*) AS n FROM jobs),
        co_skills AS (
            SELECT s.name, COUNT(js.job_id) AS co_cnt
            FROM skills s
            JOIN job_skills js ON js.skill_id = s.id
            JOIN jobs j        ON j.id = js.job_id
            JOIN companies c   ON j.company_id = c.id
            WHERE c.name = :name
            GROUP BY s.name
        ),
        mkt_skills AS (
            SELECT s.name, COUNT(js.job_id) AS mkt_cnt
            FROM skills s
            JOIN job_skills js ON js.skill_id = s.id
            GROUP BY s.name
        )
        SELECT
            cs.name                                                            AS skill,
            ROUND(100.0 * cs.co_cnt  / NULLIF((SELECT n FROM company_total), 0)) AS company_pct,
            ROUND(100.0 * ms.mkt_cnt / NULLIF((SELECT n FROM total_jobs),    0)) AS market_pct,
            ROUND(100.0 * cs.co_cnt  / NULLIF((SELECT n FROM company_total), 0))
            - ROUND(100.0 * ms.mkt_cnt / NULLIF((SELECT n FROM total_jobs),  0)) AS delta
        FROM co_skills cs
        JOIN mkt_skills ms ON cs.name = ms.name
        ORDER BY cs.co_cnt DESC
        LIMIT :lim
    """)
    with _conn() as conn:
        return pd.read_sql(sql, conn, params={"name": company_name, "lim": limit})


def company_hiring_momentum(company_name: str, weeks: int = 12) -> pd.DataFrame:
    """Weekly job posting count for a company — detect hiring acceleration/deceleration."""
    sql = text("""
        SELECT
            date_trunc('week', j.collected_at)::date  AS week_start,
            COUNT(*)                                   AS jobs_posted
        FROM jobs j
        JOIN companies c ON j.company_id = c.id
        WHERE c.name = :name
          AND j.collected_at >= NOW() - (:weeks * INTERVAL '1 week')
        GROUP BY week_start
        ORDER BY week_start
    """)
    with _conn() as conn:
        return pd.read_sql(sql, conn, params={"name": company_name, "weeks": weeks})


def search_companies(query: str, limit: int = 10) -> list[str]:
    """Fuzzy company name search — migrated from company_profile.py."""
    sql = text("""
        SELECT DISTINCT c.name
        FROM companies c
        JOIN jobs j ON j.company_id = c.id
        WHERE lower(c.name) LIKE :q
        GROUP BY c.name
        ORDER BY COUNT(j.id) DESC
        LIMIT :lim
    """)
    with _conn() as conn:
        rows = conn.execute(sql, {"q": f"%{query.lower()}%", "lim": limit}).fetchall()
    return [r[0] for r in rows]


@cached(ttl=300)
def top_companies_list(limit: int = 100) -> list[str]:
    """Top companies by job count — for autocomplete dropdowns."""
    sql = text("""
        SELECT c.name
        FROM companies c
        JOIN jobs j ON j.company_id = c.id
        GROUP BY c.name
        ORDER BY COUNT(j.id) DESC
        LIMIT :lim
    """)
    with _conn() as conn:
        rows = conn.execute(sql, {"lim": limit}).fetchall()
    return [r[0] for r in rows]


# ─── Market Pulse (time-series signals) ──────────────────────────────────────

@cached(ttl=300)
def hiring_by_week(weeks: int = 12) -> pd.DataFrame:
    """Weekly job posting count + unique companies — real collected_at timestamps."""
    sql = text("""
        SELECT
            date_trunc('week', collected_at)::date  AS week_start,
            COUNT(*)                                AS jobs_posted,
            COUNT(DISTINCT company_id)              AS companies_hiring
        FROM jobs
        WHERE collected_at >= NOW() - (:weeks * INTERVAL '1 week')
        GROUP BY week_start
        ORDER BY week_start
    """)
    with _conn() as conn:
        return pd.read_sql(sql, conn, params={"weeks": weeks})


@cached(ttl=300)
def skill_velocity(days: int = 30, limit: int = 20) -> pd.DataFrame:
    """
    Skills ranked by rate-of-change in job demand.
    Compares recent half-window vs prior half-window.
    velocity_pct > 0 = growing, < 0 = declining.
    """
    half = days // 2
    sql = text("""
        WITH recent AS (
            SELECT s.name, COUNT(*) AS cnt
            FROM skills s
            JOIN job_skills js ON js.skill_id = s.id
            JOIN jobs j        ON j.id = js.job_id
            WHERE j.collected_at >= NOW() - (:half * INTERVAL '1 day')
            GROUP BY s.name
        ),
        baseline AS (
            SELECT s.name, COUNT(*) AS cnt
            FROM skills s
            JOIN job_skills js ON js.skill_id = s.id
            JOIN jobs j        ON j.id = js.job_id
            WHERE j.collected_at >= NOW() - (:days * INTERVAL '1 day')
              AND j.collected_at <  NOW() - (:half * INTERVAL '1 day')
            GROUP BY s.name
        )
        SELECT
            r.name                                                     AS skill,
            r.cnt                                                      AS recent_count,
            COALESCE(b.cnt, 0)                                         AS baseline_count,
            CASE
                WHEN COALESCE(b.cnt, 0) = 0 THEN 100
                ELSE ROUND(100.0 * (r.cnt - COALESCE(b.cnt, 0)) / b.cnt)
            END                                                        AS velocity_pct
        FROM recent r
        LEFT JOIN baseline b ON r.name = b.name
        WHERE r.cnt >= 5
        ORDER BY velocity_pct DESC
        LIMIT :limit
    """)
    with _conn() as conn:
        return pd.read_sql(sql, conn, params={"half": half, "days": days, "limit": limit})


@cached(ttl=300)
def market_change_summary(days: int = 14) -> dict:
    """
    Concrete market change signals: new jobs, delta vs prior period,
    remote trend, top new skill. All from real DB data — never simulated.
    """
    sql = text("""
        WITH recent AS (
            SELECT id, company_id, remote_type, role_category
            FROM jobs
            WHERE collected_at >= NOW() - (:days * INTERVAL '1 day')
        ),
        prior AS (
            SELECT id, company_id, remote_type
            FROM jobs
            WHERE collected_at >= NOW() - (:days * 2 * INTERVAL '1 day')
              AND collected_at <  NOW() - (:days     * INTERVAL '1 day')
        ),
        top_new_skill AS (
            SELECT s.name
            FROM skills s
            JOIN job_skills js ON js.skill_id = s.id
            JOIN jobs j        ON j.id = js.job_id
            WHERE j.collected_at >= NOW() - (:days * INTERVAL '1 day')
            GROUP BY s.name
            ORDER BY COUNT(*) DESC LIMIT 1
        ),
        top_new_role AS (
            SELECT role_category
            FROM jobs
            WHERE collected_at >= NOW() - (:days * INTERVAL '1 day')
              AND role_category IS NOT NULL
            GROUP BY role_category
            ORDER BY COUNT(*) DESC LIMIT 1
        )
        SELECT
            (SELECT COUNT(*) FROM recent)                   AS new_jobs,
            (SELECT COUNT(*) FROM prior)                    AS new_jobs_prior,
            (SELECT COUNT(DISTINCT company_id) FROM recent) AS new_companies,
            (SELECT name FROM top_new_skill)                AS top_new_skill,
            (SELECT role_category FROM top_new_role)        AS top_new_role,
            (SELECT ROUND(100.0 * COUNT(CASE WHEN remote_type='remote' THEN 1 END) / NULLIF(COUNT(*), 0))
             FROM recent)                                   AS remote_pct_recent,
            (SELECT ROUND(100.0 * COUNT(CASE WHEN remote_type='remote' THEN 1 END) / NULLIF(COUNT(*), 0))
             FROM prior)                                    AS remote_pct_prior
    """)
    try:
        with _conn() as conn:
            row = dict(conn.execute(sql, {"days": days}).mappings().one())
        new_j   = int(row.get("new_jobs",       0) or 0)
        prior_j = int(row.get("new_jobs_prior", 0) or 0)
        row["jobs_delta_pct"] = (
            round((new_j - prior_j) / max(prior_j, 1) * 100) if prior_j > 0 else 0
        )
        rem_r = float(row.get("remote_pct_recent") or 0)
        rem_p = float(row.get("remote_pct_prior")  or 0)
        row["remote_delta_pct"] = round(rem_r - rem_p, 1)
        return row
    except Exception:
        return {}


def role_trend_by_week(weeks: int = 8) -> pd.DataFrame:
    """Weekly job count per role_category — for spotting growing/contracting roles."""
    sql = text("""
        SELECT
            date_trunc('week', collected_at)::date  AS week_start,
            role_category,
            COUNT(*)                                AS job_count
        FROM jobs
        WHERE collected_at >= NOW() - (:weeks * INTERVAL '1 week')
          AND role_category IS NOT NULL
          AND role_category NOT IN ('other', 'unclassified')
        GROUP BY week_start, role_category
        ORDER BY week_start, job_count DESC
    """)
    with _conn() as conn:
        return pd.read_sql(sql, conn, params={"weeks": weeks})


# ─── Match Me helpers ─────────────────────────────────────────────────────────

def jobs_for_scoring(limit: int = 500) -> pd.DataFrame:
    """
    Jobs with full skill lists for the weighted scoring engine.
    Includes role_category and seniority for role-aware matching.
    """
    sql = text("""
        SELECT
            j.id,
            j.title,
            c.name                                                       AS company_name,
            j.location,
            j.source_url,
            j.salary_min,
            j.salary_max,
            j.seniority,
            j.remote_type,
            j.role_category,
            COALESCE(
                array_agg(s.name ORDER BY s.mention_count DESC)
                    FILTER (WHERE s.name IS NOT NULL),
                '{}'::text[]
            )                                                            AS skills_arr
        FROM jobs j
        JOIN companies c   ON j.company_id = c.id
        LEFT JOIN job_skills js ON js.job_id  = j.id
        LEFT JOIN skills s      ON s.id       = js.skill_id
        WHERE j.extraction_status = 'done'
        GROUP BY j.id, c.name
        ORDER BY j.collected_at DESC
        LIMIT :limit
    """)
    with _conn() as conn:
        df = pd.read_sql(sql, conn, params={"limit": limit})
    if "skills_arr" in df.columns:
        df["skills_list"] = df["skills_arr"].apply(
            lambda v: list(v) if isinstance(v, list)
            else [x.strip() for x in str(v).strip("{}").split(",")
                  if x.strip() and x.strip() not in ("NULL", "")]
            if v and str(v) not in ("{}", "None") else []
        )
    else:
        df["skills_list"] = [[] for _ in range(len(df))]
    return df


# ── Platform intelligence ──────────────────────────────────────────────────────

def today_story() -> dict:
    """
    Single most striking market insight for the 'Today's Story' callout.
    Returns keys: type, headline, detail, stat, stat_label, stat_color
    Falls back gracefully when data is sparse.
    """
    with _conn() as conn:
        # Signal 1: skill commanding highest recent salaries
        try:
            row = conn.execute(text("""
                SELECT s.name, AVG(j.salary_max) AS avg_sal, COUNT(*) AS cnt
                FROM   job_skills js
                JOIN   skills s ON s.id = js.skill_id
                JOIN   jobs   j ON j.id = js.job_id
                WHERE  j.salary_max BETWEEN 30000 AND 500000
                  AND  j.collected_at >= NOW() - INTERVAL '14 days'
                GROUP  BY s.name
                HAVING COUNT(*) >= 5
                ORDER  BY AVG(j.salary_max) DESC
                LIMIT  1
            """)).fetchone()
            if row:
                return {
                    "type":       "skill_premium",
                    "headline":   f"{row[0]} commands the highest salaries right now",
                    "detail":     (
                        f"Jobs requiring {row[0]} average "
                        f"${int(row[1]):,}/yr — based on {int(row[2])} recent postings."
                    ),
                    "stat":       f"${int(row[1]) // 1000}k",
                    "stat_label": "avg salary",
                    "stat_color": "#10b981",
                }
        except Exception:
            pass

        # Signal 2: most active recruiter in the past 2 weeks
        try:
            row = conn.execute(text("""
                SELECT c.name, COUNT(*) AS cnt
                FROM   jobs j JOIN companies c ON j.company_id = c.id
                WHERE  j.collected_at >= NOW() - INTERVAL '14 days'
                GROUP  BY c.name ORDER BY cnt DESC LIMIT 1
            """)).fetchone()
            if row:
                return {
                    "type":       "top_recruiter",
                    "headline":   f"{row[0]} is the most active recruiter this week",
                    "detail":     (
                        f"{row[0]} posted {int(row[1])} jobs recently "
                        f"— worth watching their openings."
                    ),
                    "stat":       str(int(row[1])),
                    "stat_label": "new postings",
                    "stat_color": "#6366f1",
                }
        except Exception:
            pass

        # Signal 3: remote share vs prior period
        try:
            row = conn.execute(text("""
                SELECT
                    ROUND(100.0 * SUM(CASE WHEN remote_type = 'remote' THEN 1 ELSE 0 END)
                          / NULLIF(COUNT(*), 0), 1) AS remote_pct
                FROM jobs
                WHERE collected_at >= NOW() - INTERVAL '7 days'
            """)).fetchone()
            if row and row[0]:
                return {
                    "type":       "remote_share",
                    "headline":   f"{row[0]}% of new postings this week are fully remote",
                    "detail":     "Remote-first hiring continues to dominate the tech market.",
                    "stat":       f"{row[0]}%",
                    "stat_label": "remote share",
                    "stat_color": "#06b6d4",
                }
        except Exception:
            pass

    return {}


def search_stats(term: str) -> dict:
    """
    Quick stats for a search term: job count, median salary, top hiring company.
    Used for 'smart search hints' on the Browse page.
    Returns: count, median_salary, top_company
    """
    if not term or len(term.strip()) < 2:
        return {}
    with _conn() as conn:
        try:
            row = conn.execute(text("""
                SELECT
                    COUNT(*)                                                   AS cnt,
                    PERCENTILE_CONT(0.5) WITHIN GROUP (
                        ORDER BY j.salary_max
                    ) FILTER (WHERE j.salary_max > 0)                         AS med_sal,
                    (
                        SELECT c2.name
                        FROM   jobs j2 JOIN companies c2 ON j2.company_id = c2.id
                        WHERE  j2.title ILIKE :pat OR j2.description ILIKE :pat
                        GROUP  BY c2.name ORDER BY COUNT(*) DESC LIMIT 1
                    )                                                          AS top_co
                FROM   jobs j
                WHERE  j.title ILIKE :pat OR j.description ILIKE :pat
            """), {"pat": f"%{term.strip()}%"}).fetchone()
            if row:
                return {
                    "count":         int(row[0] or 0),
                    "median_salary": int(row[1] or 0),
                    "top_company":   str(row[2] or ""),
                }
        except Exception:
            pass
    return {}
