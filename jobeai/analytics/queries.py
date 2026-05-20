"""
JobeAI Analytics — All database queries.
Every function is cached with @cached(ttl=300).
Every salary query filters: salary_max < SALARY_MAX_CEILING.
"""

import logging
import time

import pandas as pd
from sqlalchemy import text

from jobeai.config.settings import get_settings
from jobeai.db.session import get_engine, get_session

_SQ = get_settings()
SALARY_MIN_FLOOR = int(_SQ.salary_min_floor)
SALARY_MAX_CEILING = int(_SQ.salary_max_ceiling)
CACHE_TTL_DEFAULT = int(_SQ.cache_ttl_seconds)

logger = logging.getLogger(__name__)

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

@cached(ttl=300)
def overview_metrics() -> dict:
    sql = text(f"""
        SELECT
            COUNT(j.id)                                          AS total_jobs,
            COUNT(DISTINCT c.id)                                 AS total_companies,
            COUNT(j.id) FILTER (WHERE c.country = 'US')         AS us_jobs,
            COUNT(j.id) FILTER (WHERE c.country = 'GB')         AS uk_jobs,
            COUNT(j.id) FILTER (
                WHERE (j.salary_min IS NOT NULL AND j.salary_min > 0)
                   OR (j.salary_max IS NOT NULL AND j.salary_max > 0)
            )                                                    AS jobs_with_salary,
            COUNT(j.id) FILTER (WHERE j.remote_type = 'remote') AS remote_jobs,
            COUNT(j.id) FILTER (
                WHERE j.extraction_status = 'done'
            )                                                    AS extracted,
            PERCENTILE_CONT(0.5) WITHIN GROUP (
                ORDER BY (j.salary_min + j.salary_max) / 2.0
            ) FILTER (
                WHERE j.salary_min > {SALARY_MIN_FLOOR}
                  AND j.salary_max < {SALARY_MAX_CEILING}
                  AND j.salary_min < j.salary_max
            )                                                    AS avg_salary,
            COUNT(DISTINCT UPPER(TRIM(c.country))) FILTER (
                WHERE c.country IS NOT NULL
                  AND LENGTH(TRIM(c.country)) = 2
                  AND TRIM(c.country) ~ '^[A-Za-z]{{2}}$'
            )                                                    AS n_countries
        FROM jobs j
        JOIN companies c ON j.company_id = c.id
    """)
    with _conn() as conn:
        row = conn.execute(sql).mappings().one()
    d = dict(row)
    total     = int(d.get("total_jobs") or 0)
    extracted = int(d.get("extracted")  or 0)
    avg_sal   = float(d.get("avg_salary") or 0)
    d["ai_pct"]       = round(extracted / max(total, 1) * 100)
    d["avg_salary_k"] = int(avg_sal) // 1000
    return d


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


@cached(ttl=300)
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


# ─── Salary ──────────────────────────────────────────────────────────────────

@cached(ttl=300)
def salary_by_title(min_postings: int = 2, limit: int = 15) -> pd.DataFrame:
    sql = text(f"""
        SELECT
            title,
            ROUND(AVG(COALESCE(salary_min, salary_max)))  AS avg_min,
            ROUND(AVG(COALESCE(salary_max, salary_min)))  AS avg_max,
            ROUND(AVG(
                (COALESCE(salary_min, salary_max) + COALESCE(salary_max, salary_min)) / 2.0
            ))                                            AS avg_mid,
            COUNT(*)                                      AS postings
        FROM jobs
        WHERE salary_min > {SALARY_MIN_FLOOR}
          AND salary_max < {SALARY_MAX_CEILING}
          AND salary_min < salary_max
        GROUP BY title
        HAVING COUNT(*) >= :min_postings
        ORDER BY avg_max DESC
        LIMIT :limit
    """)
    with _conn() as conn:
        return pd.read_sql(sql, conn, params={"min_postings": min_postings, "limit": limit})


@cached(ttl=300)
def salary_histogram() -> pd.DataFrame:
    """Midpoint salaries for histogram — shows distribution shape."""
    sql = text(f"""
        SELECT ROUND((salary_min + salary_max) / 2 / 10000.0) * 10000 AS bucket,
               COUNT(*) AS count
        FROM jobs
        WHERE salary_min > {SALARY_MIN_FLOOR}
          AND salary_max < {SALARY_MAX_CEILING}
          AND salary_min < salary_max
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
            result = session.execute(text(f"""
                SELECT s.name as skill,
                    COUNT(DISTINCT js.job_id) as job_count,
                    ROUND(AVG((j.salary_min + j.salary_max) / 2)) as avg_salary
                FROM skills s
                JOIN job_skills js ON s.id = js.skill_id
                JOIN jobs j ON js.job_id = j.id
                WHERE j.salary_min > {SALARY_MIN_FLOOR}
                  AND j.salary_max < {SALARY_MAX_CEILING}
                  AND j.salary_min < j.salary_max
                GROUP BY s.name
                HAVING COUNT(DISTINCT js.job_id) >= 10
                ORDER BY avg_salary DESC
                LIMIT :limit
            """), {"limit": limit})
            return [dict(r._mapping) for r in result]
        except Exception as e:
            logger.warning("get_skill_salary_impact error: %s", e)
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
    sql = text(f"""
        SELECT
            role_category,
            ROUND(AVG(salary_min))                        AS avg_min,
            ROUND(AVG(salary_max))                        AS avg_max,
            ROUND(AVG((salary_min + salary_max) / 2))     AS avg_mid,
            COUNT(*)                                       AS postings
        FROM jobs
        WHERE role_category IS NOT NULL
          AND salary_min > {SALARY_MIN_FLOOR}
          AND salary_max < {SALARY_MAX_CEILING}
          AND salary_min < salary_max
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

@cached(ttl=300)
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


@cached(ttl=300)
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
        f"j.salary_min > {SALARY_MIN_FLOOR}",
        f"j.salary_max < {SALARY_MAX_CEILING}",
        "j.salary_min < j.salary_max",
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
    sql = text(f"""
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
                CASE WHEN j.salary_min > {SALARY_MIN_FLOOR}
                          AND j.salary_max < {SALARY_MAX_CEILING}
                          AND j.salary_min < j.salary_max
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


@cached(ttl=300)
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


@cached(ttl=300)
def job_by_id(job_id: int) -> dict | None:
    """Full job detail by primary key.  Returns None if not found."""
    sql = text("""
        SELECT
            j.id,            j.title,        j.location,
            j.description,   j.salary_min,   j.salary_max,
            j.remote_type,   j.seniority,    j.source,
            j.source_url,    j.collected_at, j.posted_date,
            j.role_category, j.extraction_status,
            c.name AS company, c.country
        FROM jobs j
        JOIN companies c ON j.company_id = c.id
        WHERE j.id = :job_id
    """)
    skills_sql = text("""
        SELECT s.name
        FROM skills s
        JOIN job_skills js ON s.id = js.skill_id
        WHERE js.job_id = :job_id
        ORDER BY s.name
    """)
    with _conn() as conn:
        row = conn.execute(sql, {"job_id": job_id}).mappings().first()
        if row is None:
            return None
        d = dict(row)
        skill_rows = conn.execute(skills_sql, {"job_id": job_id}).fetchall()
        d["skills"] = [r[0] for r in skill_rows]
    return d


# ─── Premium analytics (hero + redesigned pages) ─────────────────────────────

@cached(ttl=300)
def hero_stats() -> dict:
    """Hero section stats — rewritten with CTEs to avoid repeated full-table subqueries."""
    sql = text(f"""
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
            WHERE salary_min > {SALARY_MIN_FLOOR}
              AND salary_max < {SALARY_MAX_CEILING}
              AND salary_min < salary_max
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
    """Top skills with mention count and % of skill-analyzed jobs — for bar charts.

    Denominator = COUNT(DISTINCT job_id) FROM job_skills, i.e. jobs that
    actually have skills populated, not all extracted jobs.  This gives the
    realistic 'X% of jobs require this skill' figure.
    """
    sql = text("""
        SELECT
            s.name                                                          AS skill,
            s.category,
            COUNT(DISTINCT js.job_id)                                       AS mention_count,
            ROUND(100.0 * COUNT(DISTINCT js.job_id) /
                NULLIF(
                    (SELECT COUNT(DISTINCT job_id) FROM job_skills),
                    0
                ))                                                          AS pct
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
    """Salary range by AI-extracted seniority level.

    Uses percentile-based min/max (P25/P75) to eliminate outliers.
    Salary band: 5k–400k to exclude hourly rates and multi-million errors.
    Groups by LOWER(TRIM(seniority)) to prevent duplicate rows.
    """
    sql = text(f"""
        SELECT
            LOWER(TRIM(j.seniority))                                        AS seniority,
            COUNT(*)                                                        AS job_count,
            ROUND(PERCENTILE_CONT(0.5) WITHIN GROUP
                (ORDER BY (j.salary_min + j.salary_max) / 2.0))            AS median_sal,
            ROUND(AVG((j.salary_min + j.salary_max) / 2.0))                AS avg_sal,
            ROUND(PERCENTILE_CONT(0.25) WITHIN GROUP
                (ORDER BY j.salary_min))                                    AS min_sal,
            ROUND(PERCENTILE_CONT(0.75) WITHIN GROUP
                (ORDER BY j.salary_max))                                    AS max_sal,
            COUNT(*) FILTER (WHERE UPPER(c.country) = 'GB')                AS uk_count,
            COUNT(*) FILTER (WHERE UPPER(c.country) = 'US')                AS us_count
        FROM jobs j
        JOIN companies c ON j.company_id = c.id
        WHERE j.salary_min > {SALARY_MIN_FLOOR}
          AND j.salary_max < {SALARY_MAX_CEILING}
          AND j.salary_min < j.salary_max
          AND j.seniority IS NOT NULL
          AND TRIM(j.seniority) != ''
          AND LOWER(TRIM(j.seniority)) NOT IN ('unknown', 'unspecified', 'n/a', 'other')
        GROUP BY LOWER(TRIM(j.seniority))
        HAVING COUNT(*) >= 10
        ORDER BY median_sal ASC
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

@cached(ttl=300)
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


# ─── Match Me helpers ─────────────────────────────────────────────────────────

@cached(ttl=300)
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


@cached(ttl=300)
def jobs_matching_user_skills(user_skills: list[str], limit: int = 5) -> pd.DataFrame:
    """
    Jobs that need at least one of the user's skills.
    Ranks by number of overlapping skills, then recency.
    """
    if not user_skills:
        return pd.DataFrame()
    sql = text("""
        SELECT
            j.id,
            j.title,
            c.name AS company_name,
            j.location,
            j.source_url,
            j.salary_min,
            j.salary_max,
            j.seniority,
            COUNT(DISTINCT s.id) AS overlap
        FROM jobs j
        JOIN companies c   ON j.company_id = c.id
        JOIN job_skills js ON j.id = js.job_id
        JOIN skills s      ON s.id = js.skill_id
        WHERE LOWER(s.name) = ANY(:user_skills)
          AND j.extraction_status = 'done'
        GROUP BY j.id, c.name
        ORDER BY overlap DESC, j.id DESC
        LIMIT :limit
    """)
    with _conn() as conn:
        return pd.read_sql(
            sql, conn,
            params={
                "user_skills": [s.lower() for s in user_skills],
                "limit":       limit,
            },
        )


# ── Platform intelligence ──────────────────────────────────────────────────────

@cached(ttl=300)
def today_story() -> dict:
    """
    Single most striking market insight for the 'Today's Story' callout.
    Returns keys: type, headline, detail, stat, stat_label, stat_color
    Falls back gracefully when data is sparse.
    """
    with _conn() as conn:
        # Signal 1: skill commanding highest recent salaries
        try:
            row = conn.execute(text(f"""
                SELECT s.name, AVG(j.salary_max) AS avg_sal, COUNT(*) AS cnt
                FROM   job_skills js
                JOIN   skills s ON s.id = js.skill_id
                JOIN   jobs   j ON j.id = js.job_id
                WHERE  j.salary_max BETWEEN {SALARY_MIN_FLOOR} AND {SALARY_MAX_CEILING}
                  AND  j.salary_min > {SALARY_MIN_FLOOR}
                  AND  j.salary_min < j.salary_max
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
                    "stat_color": "#1D6B48",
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
                    "stat_color": "#1E40AF",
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
                    "stat_color": "#0C7AB0",
                }
        except Exception:
            pass

    return {}


@cached(ttl=300)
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
            row = conn.execute(text(f"""
                SELECT
                    COUNT(*)                                                   AS cnt,
                    PERCENTILE_CONT(0.5) WITHIN GROUP (
                        ORDER BY j.salary_max
                    ) FILTER (WHERE j.salary_max > {SALARY_MIN_FLOOR}
                                AND j.salary_max < {SALARY_MAX_CEILING})                    AS med_sal,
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


# ─── Market Intelligence queries ─────────────────────────────────────────────

@cached(ttl=300)
def get_remote_breakdown() -> list:
    """Remote / Hybrid / On-site breakdown — for Market Intelligence donut."""
    try:
        sql = text("""
            SELECT
                COALESCE(remote_type, 'unknown') AS remote_type,
                COUNT(*) AS count
            FROM jobs
            WHERE remote_type IS NOT NULL
              AND remote_type != ''
              AND remote_type != 'unknown'
            GROUP BY remote_type
            ORDER BY count DESC
        """)
        with _conn() as conn:
            rows = conn.execute(sql).fetchall()
            return [dict(r._mapping) for r in rows]
    except Exception as e:
        logger.warning("get_remote_breakdown: %s", e)
        return []


@cached(ttl=300)
def get_top_companies(n: int = 15) -> list:
    """Top N companies by job count with average disclosed salary."""
    try:
        sql = text(f"""
            SELECT
                c.name,
                COUNT(j.id) AS job_count,
                ROUND(
                    AVG((j.salary_min + j.salary_max) / 2.0)
                    FILTER (WHERE j.salary_min > {SALARY_MIN_FLOOR}
                               AND j.salary_max < {SALARY_MAX_CEILING}
                               AND j.salary_min < j.salary_max)
                ) AS avg_salary
            FROM companies c
            JOIN jobs j ON j.company_id = c.id
            GROUP BY c.id, c.name
            ORDER BY job_count DESC
            LIMIT :n
        """)
        with _conn() as conn:
            rows = conn.execute(sql, {"n": n}).fetchall()
            return [dict(r._mapping) for r in rows]
    except Exception as e:
        logger.warning("get_top_companies: %s", e)
        return []


@cached(ttl=300)
def get_skill_salary_matrix(n: int = 20) -> list:
    """Skill × salary bubble data — demand (job count) vs average salary."""
    try:
        sql = text(f"""
            SELECT
                s.name AS skill,
                COUNT(DISTINCT js.job_id) AS job_count,
                ROUND(AVG((j.salary_min + j.salary_max) / 2.0)) AS avg_salary
            FROM skills s
            JOIN job_skills js ON s.id = js.skill_id
            JOIN jobs j ON j.id = js.job_id
            WHERE j.salary_min > {SALARY_MIN_FLOOR}
              AND j.salary_max < {SALARY_MAX_CEILING}
              AND j.salary_min < j.salary_max
            GROUP BY s.id, s.name
            HAVING COUNT(DISTINCT js.job_id) > 5
            ORDER BY avg_salary DESC
            LIMIT :n
        """)
        with _conn() as conn:
            rows = conn.execute(sql, {"n": n}).fetchall()
            return [dict(r._mapping) for r in rows]
    except Exception as e:
        logger.warning("get_skill_salary_matrix: %s", e)
        return []


@cached(ttl=300)
def get_jobs_over_time() -> list:
    """Daily job collection counts for last 30 days — list format for MI chart."""
    try:
        df = jobs_over_time(30)
        if df.empty:
            return []
        return df.rename(columns={"new_jobs": "count"}).to_dict("records")
    except Exception as e:
        logger.warning("get_jobs_over_time: %s", e)
        return []


# ─── Skill Gap Advisor ──────────────────────────────────────────────────────

@cached(ttl=300)
def get_skill_gap_for_role(
    target_role: str,
    user_skills: tuple[str, ...] = (),
    limit: int = 10,
) -> dict:
    """Given a target role and current skills, return the most valuable skills to learn."""
    try:
        with _conn() as conn:
            # Find jobs matching target role
            role_jobs = conn.execute(text("""
                SELECT j.id
                FROM jobs j
                WHERE j.extraction_status = 'done'
                  AND (
                    LOWER(j.title) LIKE :role
                    OR LOWER(j.role_category) LIKE :role
                  )
                LIMIT 2000
            """), {"role": f"%{target_role.lower()}%"}).fetchall()

            if not role_jobs:
                return {"skill_gaps": [], "total_jobs": 0}

            job_ids = [r[0] for r in role_jobs]
            total = len(job_ids)

            # Skills most needed in those jobs (with salary data)
            needed = conn.execute(text(f"""
                SELECT s.name,
                       COUNT(DISTINCT js.job_id)     AS freq,
                       ROUND(AVG(
                           CASE WHEN j.salary_min > {SALARY_MIN_FLOOR} AND j.salary_max < {SALARY_MAX_CEILING}
                                THEN (j.salary_min + j.salary_max) / 2.0
                           END
                       ))                            AS avg_salary
                FROM skills s
                JOIN job_skills js ON s.id = js.skill_id
                JOIN jobs j        ON j.id = js.job_id
                WHERE js.job_id = ANY(:ids)
                GROUP BY s.id, s.name
                ORDER BY freq DESC
                LIMIT 30
            """), {"ids": job_ids}).fetchall()

            user_lower = {sk.lower() for sk in user_skills}

            gaps = []
            for r in needed:
                skill = r[0]
                if skill.lower() in user_lower:
                    continue
                freq = int(r[1])
                avg_sal = int(r[2] or 0)
                freq_pct = round(freq / max(total, 1) * 100)
                gaps.append({
                    "skill":      skill,
                    "frequency":  freq,
                    "pct":        freq_pct,
                    "avg_salary": avg_sal,
                    "salary_k":   avg_sal // 1000,
                    "priority": (
                        "critical"  if freq_pct > 40 else
                        "important" if freq_pct > 20 else
                        "useful"
                    ),
                })

            return {
                "target_role": target_role,
                "total_jobs":  total,
                "user_skills": list(user_skills),
                "skill_gaps":  gaps[:limit],
            }
    except Exception as e:
        logger.warning("get_skill_gap_for_role: %s", e)
        return {"skill_gaps": [], "total_jobs": 0}


@cached(ttl=300)
def get_fastest_growing_skills(days: int = 30, limit: int = 10) -> list[dict]:
    """Skills with fastest-growing demand (recent vs total ratio)."""
    try:
        with _conn() as conn:
            rows = conn.execute(text("""
                SELECT s.name,
                       COUNT(DISTINCT js.job_id) AS total,
                       COUNT(DISTINCT
                           CASE WHEN j.collected_at > NOW() - INTERVAL '14 days'
                                THEN js.job_id END
                       ) AS recent
                FROM skills s
                JOIN job_skills js ON s.id = js.skill_id
                JOIN jobs j        ON j.id = js.job_id
                GROUP BY s.id, s.name
                HAVING COUNT(DISTINCT js.job_id) > 50
                ORDER BY (
                    COUNT(DISTINCT
                        CASE WHEN j.collected_at > NOW() - INTERVAL '14 days'
                             THEN js.job_id END
                    )::float / NULLIF(COUNT(DISTINCT js.job_id), 0)
                ) DESC
                LIMIT :limit
            """), {"limit": limit}).fetchall()

            return [
                {
                    "skill":  r[0],
                    "total":  int(r[1]),
                    "recent": int(r[2]),
                    "trend":  round(int(r[2]) / max(int(r[1]), 1) * 100),
                }
                for r in rows
            ]
    except Exception as e:
        logger.warning("get_fastest_growing_skills: %s", e)
        return []


# ─── AI Impact / Readiness ──────────────────────────────────────────────────

@cached(ttl=3600)
def get_ai_impact_by_role() -> list[dict]:
    """AI safety/risk score per role category based on real job description analysis."""
    try:
        with _conn() as conn:
            rows = conn.execute(text(f"""
                SELECT
                    role_category,
                    COUNT(*)                                          AS total,
                    COUNT(CASE WHEN
                        LOWER(description) LIKE '%ai tool%'
                        OR LOWER(description) LIKE '%copilot%'
                        OR LOWER(description) LIKE '%automate%'
                        OR LOWER(description) LIKE '%gpt%'
                        OR LOWER(description) LIKE '%llm%'
                        OR LOWER(description) LIKE '%generative ai%'
                    THEN 1 END)                                       AS ai_mentions,
                    COUNT(CASE WHEN
                        LOWER(title) LIKE '%ai%'
                        OR LOWER(title) LIKE '%ml%'
                        OR LOWER(title) LIKE '%machine learning%'
                    THEN 1 END)                                       AS ai_roles,
                    ROUND(PERCENTILE_CONT(0.5) WITHIN GROUP (
                        ORDER BY (salary_min + salary_max) / 2.0
                    ))                                                AS median_salary
                FROM jobs
                WHERE role_category IS NOT NULL
                  AND extraction_status = 'done'
                  AND salary_min > {SALARY_MIN_FLOOR}
                  AND salary_max < {SALARY_MAX_CEILING}
                GROUP BY role_category
                HAVING COUNT(*) > 10
                ORDER BY total DESC
            """)).fetchall()

            results = []
            for r in rows:
                total     = int(r[1])
                ai_ment   = int(r[2])
                ai_roles  = int(r[3])
                med_sal   = int(r[4] or 0)

                ai_pct      = round(ai_ment / max(total, 1) * 100)
                ai_role_pct = round(ai_roles / max(total, 1) * 100)

                risk   = max(0, min(100, ai_pct - ai_role_pct * 2))
                safety = max(0, min(100, int(100 - risk + ai_role_pct * 1.5)))

                results.append({
                    "role":          r[0],
                    "total":         total,
                    "ai_pct":        ai_pct,
                    "ai_role_pct":   ai_role_pct,
                    "risk_score":    risk,
                    "safety_score":  safety,
                    "median_salary": med_sal,
                    "verdict": (
                        "AI-Native"    if ai_role_pct > 30 else
                        "AI-Resilient" if risk < 20 else
                        "Adapting"     if risk < 50 else
                        "Disrupted"
                    ),
                })

            return sorted(results, key=lambda x: x["safety_score"], reverse=True)
    except Exception as e:
        logger.warning("get_ai_impact_by_role: %s", e)
        return []


# ─── Global Salary Comparison ───────────────────────────────────────────────

_COUNTRY_NAMES = {
    "US": "\U0001f1fa\U0001f1f8 United States",
    "GB": "\U0001f1ec\U0001f1e7 United Kingdom",
    "DE": "\U0001f1e9\U0001f1ea Germany",
    "CA": "\U0001f1e8\U0001f1e6 Canada",
    "AU": "\U0001f1e6\U0001f1fa Australia",
    "FR": "\U0001f1eb\U0001f1f7 France",
    "NL": "\U0001f1f3\U0001f1f1 Netherlands",
    "SG": "\U0001f1f8\U0001f1ec Singapore",
    "IN": "\U0001f1ee\U0001f1f3 India",
    "BR": "\U0001f1e7\U0001f1f7 Brazil",
    "IL": "\U0001f1ee\U0001f1f1 Israel",
    "ES": "\U0001f1ea\U0001f1f8 Spain",
    "PL": "\U0001f1f5\U0001f1f1 Poland",
    "SE": "\U0001f1f8\U0001f1ea Sweden",
    "CH": "\U0001f1e8\U0001f1ed Switzerland",
    "IE": "\U0001f1ee\U0001f1ea Ireland",
    "IT": "\U0001f1ee\U0001f1f9 Italy",
    "AT": "\U0001f1e6\U0001f1f9 Austria",
    "BE": "\U0001f1e7\U0001f1ea Belgium",
    "NZ": "\U0001f1f3\U0001f1ff New Zealand",
    "MX": "\U0001f1f2\U0001f1fd Mexico",
    "ZA": "\U0001f1ff\U0001f1e6 South Africa",
}


@cached(ttl=300)
def get_salary_by_country_and_role(role_fragment: str = "python") -> list[dict]:
    """Median salary comparison across countries for a given role keyword."""
    try:
        with _conn() as conn:
            rows = conn.execute(text(f"""
                SELECT
                    UPPER(c.country)                              AS country,
                    COUNT(*)                                      AS jobs,
                    ROUND(PERCENTILE_CONT(0.5) WITHIN GROUP (
                        ORDER BY (j.salary_min + j.salary_max) / 2
                    ))                                            AS median_sal,
                    ROUND(MIN(j.salary_min))                      AS min_sal,
                    ROUND(MAX(j.salary_max))                      AS max_sal
                FROM jobs j
                JOIN companies c ON j.company_id = c.id
                WHERE j.salary_min > {SALARY_MIN_FLOOR}
                  AND j.salary_max < {SALARY_MAX_CEILING}
                  AND j.salary_min < j.salary_max
                  AND LOWER(j.title) LIKE :role
                  AND c.country IS NOT NULL
                  AND LENGTH(c.country) = 2
                GROUP BY c.country
                HAVING COUNT(*) >= 3
                ORDER BY median_sal DESC
            """), {"role": f"%{role_fragment.lower()}%"}).fetchall()

            return [
                {
                    "country":  r[0],
                    "name":     _COUNTRY_NAMES.get(r[0], f"\U0001f30d {r[0]}"),
                    "jobs":     int(r[1]),
                    "median":   int(r[2] or 0),
                    "median_k": int(r[2] or 0) // 1000,
                    "min_k":    int(r[3] or 0) // 1000,
                    "max_k":    int(r[4] or 0) // 1000,
                }
                for r in rows
            ]
    except Exception as e:
        logger.warning("get_salary_by_country_and_role: %s", e)
        return []


# ─── ATS Keyword Intelligence ────────────────────────────────────────────────

@cached(ttl=300)
def get_ats_keywords(role: str, limit: int = 30) -> dict:
    """Most frequent skills/tools in job descriptions for a given role.

    Returns dict with total_jobs, role, skills[], tools[], verbs[].
    Each item has name, count, pct, priority (must_have / important / nice_to_have).
    """
    try:
        with get_session() as s:
            rows = s.execute(text("""
                SELECT j.description, j.title, j.seniority
                FROM jobs j
                WHERE (LOWER(j.title) LIKE :role
                       OR LOWER(j.role_category) LIKE :role)
                  AND j.description IS NOT NULL
                  AND LENGTH(j.description) > 100
                LIMIT 500
            """), {"role": f"%{role.lower()}%"}).fetchall()

            if not rows:
                return {"total_jobs": 0, "skills": [], "tools": [], "verbs": []}

            skill_rows = s.execute(text("""
                SELECT s.name, COUNT(DISTINCT js.job_id) AS freq
                FROM skills s
                JOIN job_skills js ON s.id = js.skill_id
                JOIN jobs j ON j.id = js.job_id
                WHERE LOWER(j.title) LIKE :role
                   OR LOWER(j.role_category) LIKE :role
                GROUP BY s.id, s.name
                ORDER BY freq DESC
                LIMIT :limit
            """), {"role": f"%{role.lower()}%", "limit": limit}).fetchall()

            total = len(rows)

            _TOOLS = {
                "docker", "kubernetes", "git", "jira", "confluence", "jenkins",
                "github", "gitlab", "terraform", "ansible", "grafana",
                "prometheus", "datadog", "aws", "gcp", "azure", "linux",
                "bash", "figma", "notion", "slack", "tableau", "powerbi",
                "airflow", "spark", "kafka",
            }
            _VERBS = {
                "design", "build", "develop", "lead", "manage", "architect",
                "optimize", "deploy", "implement", "collaborate", "mentor",
                "drive", "own", "scale", "analyze", "monitor", "maintain",
                "create", "deliver", "support",
            }

            skill_list, tool_list, verb_list = [], [], []
            for r in skill_rows:
                pct = round(r.freq / max(total, 1) * 100)
                item = {
                    "name": r.name,
                    "count": r.freq,
                    "pct": pct,
                    "priority": (
                        "must_have" if pct > 40
                        else "important" if pct > 20
                        else "nice_to_have"
                    ),
                }
                name_lower = r.name.lower()
                if name_lower in _VERBS:
                    verb_list.append(item)
                elif name_lower in _TOOLS:
                    tool_list.append(item)
                else:
                    skill_list.append(item)

            return {
                "total_jobs": total,
                "role": role,
                "skills": skill_list[:20],
                "tools": tool_list[:10],
                "verbs": verb_list[:10],
            }
    except Exception as e:
        logger.warning("get_ats_keywords: %s", e)
        return {"total_jobs": 0, "skills": [], "tools": [], "verbs": []}
