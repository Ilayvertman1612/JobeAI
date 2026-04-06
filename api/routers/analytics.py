"""
Analytics endpoints — all require Bearer auth.

GET /api/analytics/skills/trending      (cache 1 h)
GET /api/analytics/salaries             (cache 6 h)
GET /api/analytics/market/trends        (cache 12 h)
GET /api/analytics/locations/heatmap    (cache 6 h)
GET /api/analytics/jobs/freshness       (cache 30 min)
"""

import math
import time
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse

from api.auth import get_api_key
from api.cache import cache
from jobeai.analytics.queries import (
    jobs_freshness,
    jobs_over_time,
    locations_heatmap,
    role_category_breakdown,
    salary_analytics,
    trending_skills,
)

router = APIRouter(prefix="/api/analytics", tags=["Analytics"])


# ── Helpers ───────────────────────────────────────────────────────────────────

def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _clean(val: Any) -> Any:
    """Replace float NaN with None for JSON safety."""
    if isinstance(val, float) and math.isnan(val):
        return None
    return val


def _df_records(df) -> list[dict]:
    return [{k: _clean(v) for k, v in row.items()} for row in df.to_dict("records")]


def _envelope(data: Any, start: float, hit: bool) -> dict:
    return {
        "success": True,
        "data": data,
        "meta": {
            "generated_at": _now_iso(),
            "query_time_ms": round((time.monotonic() - start) * 1000, 2),
            "version": "1.0",
            "cache": "HIT" if hit else "MISS",
        },
    }


def _cached(key: str, ttl: int, fn):
    """Check cache; call fn() on miss; return (data, hit_bool)."""
    hit, data = cache.get(key)
    if not hit:
        data = fn()
        cache.set(key, data, ttl)
    return data, hit


def _direction(this: int, last: int) -> str:
    if last == 0:
        return "new" if this > 0 else "stable"
    diff = this - last
    if diff > 0:
        return "rising"
    if diff < 0:
        return "falling"
    return "stable"


def _change_pct(this: int, last: int) -> float:
    if last == 0:
        return 100.0 if this > 0 else 0.0
    return round((this - last) / last * 100, 1)


# ── GET /api/analytics/skills/trending ───────────────────────────────────────

@router.get(
    "/skills/trending",
    summary="Trending skills",
    description=(
        "Top 20 most in-demand skills this week vs last week, "
        "with % change and rising/falling indicator. "
        "Filter by role category with `?role=software_engineering`."
    ),
    responses={200: {"description": "Skill trend list"}},
)
async def skills_trending(
    role: str | None = Query(
        None,
        description="Filter by role category (requires AI extraction to be run first). "
                    "E.g. software_engineering, data, devops, ai_ml, security",
    ),
    limit: int = Query(20, ge=1, le=50, description="Number of skills to return"),
    _key: str = Depends(get_api_key),
) -> JSONResponse:
    t0 = time.monotonic()
    cache_key = f"trending_skills:{role}:{limit}"

    def _build() -> dict:
        df = trending_skills(role=role, limit=limit)
        skills = []
        for row in df.to_dict("records"):
            tw = int(row.get("this_week") or 0)
            lw = int(row.get("last_week") or 0)
            skills.append({
                "skill":      row["skill"],
                "category":   row.get("category"),
                "this_week":  tw,
                "last_week":  lw,
                "change_pct": _change_pct(tw, lw),
                "direction":  _direction(tw, lw),
                "total":      int(row.get("total") or 0),
            })
        return {"role": role, "skills": skills, "total_skills_tracked": len(skills)}

    data, hit = _cached(cache_key, ttl=3600, fn=_build)
    resp = JSONResponse(_envelope(data, t0, hit))
    resp.headers["X-Cache"] = "HIT" if hit else "MISS"
    return resp


# ── GET /api/analytics/salaries ───────────────────────────────────────────────

@router.get(
    "/salaries",
    summary="Salary analytics",
    description=(
        "Average, min, and max salary grouped by role title. "
        "Only jobs with salary data are included. "
        "Filter with `?role=`, `?location=`, `?seniority=`."
    ),
)
async def salaries(
    role: str | None = Query(None, description="role_category filter (e.g. data, devops)"),
    location: str | None = Query(None, description="Partial location match (e.g. london, new york)"),
    seniority: str | None = Query(None, description="junior | mid | senior | lead | director"),
    _key: str = Depends(get_api_key),
) -> JSONResponse:
    t0 = time.monotonic()
    cache_key = f"salaries:{role}:{location}:{seniority}"

    def _build() -> dict:
        df = salary_analytics(role=role, location=location, seniority=seniority)
        results = _df_records(df)
        return {
            "filters": {"role": role, "location": location, "seniority": seniority},
            "results": results,
            "total_results": len(results),
        }

    data, hit = _cached(cache_key, ttl=21600, fn=_build)  # 6h
    resp = JSONResponse(_envelope(data, t0, hit))
    resp.headers["X-Cache"] = "HIT" if hit else "MISS"
    return resp


# ── GET /api/analytics/market/trends ─────────────────────────────────────────

@router.get(
    "/market/trends",
    summary="Job market trends",
    description=(
        "Daily job volume over the last 30 days plus sector breakdown. "
        "Includes week-over-week growth direction per sector."
    ),
)
async def market_trends(_key: str = Depends(get_api_key)) -> JSONResponse:
    t0 = time.monotonic()
    cache_key = "market_trends:v1"

    def _build() -> dict:
        # Daily volume
        vol_df = jobs_over_time(days=30)
        daily = [
            {"day": str(row["day"]), "new_jobs": int(row["new_jobs"])}
            for row in vol_df.to_dict("records")
        ]

        # Sector breakdown (title-based fallback until AI extraction runs)
        sector_df = role_category_breakdown()
        # Approximate this_week / last_week from total only — we don't have
        # per-sector daily counts without a heavier query, so we report totals.
        sectors = []
        for row in sector_df.to_dict("records"):
            total = int(row.get("count") or 0)
            sectors.append({
                "sector":      row["role_category"],
                "total":       total,
                "this_week":   None,   # needs per-day breakdown query
                "last_week":   None,
                "change_pct":  None,
                "direction":   "stable",
            })

        total_new = int(vol_df["new_jobs"].sum()) if not vol_df.empty else 0
        return {
            "daily_volume": daily,
            "sectors": sectors,
            "summary": {
                "days_covered": 30,
                "total_new_jobs": total_new,
                "note": "Sector week-over-week requires AI extraction to be run first",
            },
        }

    data, hit = _cached(cache_key, ttl=43200, fn=_build)  # 12h
    resp = JSONResponse(_envelope(data, t0, hit))
    resp.headers["X-Cache"] = "HIT" if hit else "MISS"
    return resp


# ── GET /api/analytics/locations/heatmap ──────────────────────────────────────

@router.get(
    "/locations/heatmap",
    summary="Location heatmap",
    description=(
        "Top 15 cities ranked by job volume with remote ratio and avg salary. "
        "Excludes purely 'Remote' location entries."
    ),
)
async def locations_heatmap_endpoint(
    limit: int = Query(15, ge=1, le=50),
    _key: str = Depends(get_api_key),
) -> JSONResponse:
    t0 = time.monotonic()
    cache_key = f"locations_heatmap:{limit}"

    def _build() -> dict:
        df = locations_heatmap(limit=limit)
        locs = _df_records(df)
        return {"locations": locs, "total_locations": len(locs)}

    data, hit = _cached(cache_key, ttl=21600, fn=_build)  # 6h
    resp = JSONResponse(_envelope(data, t0, hit))
    resp.headers["X-Cache"] = "HIT" if hit else "MISS"
    return resp


# ── GET /api/analytics/jobs/freshness ────────────────────────────────────────

@router.get(
    "/jobs/freshness",
    summary="Ingestion freshness",
    description=(
        "How many jobs were ingested in the last 24h, 7d, and 30d, "
        "broken down by source (Adzuna, Remotive, etc.)."
    ),
)
async def jobs_freshness_endpoint(_key: str = Depends(get_api_key)) -> JSONResponse:
    t0 = time.monotonic()
    cache_key = "jobs_freshness:v1"

    def _build() -> dict:
        df = jobs_freshness()
        sources = _df_records(df)
        totals = {
            "last_24h": sum(int(r.get("last_24h") or 0) for r in sources),
            "last_7d":  sum(int(r.get("last_7d")  or 0) for r in sources),
            "last_30d": sum(int(r.get("last_30d") or 0) for r in sources),
            "total":    sum(int(r.get("total")    or 0) for r in sources),
        }
        return {"sources": sources, "totals": totals}

    data, hit = _cached(cache_key, ttl=1800, fn=_build)  # 30 min
    resp = JSONResponse(_envelope(data, t0, hit))
    resp.headers["X-Cache"] = "HIT" if hit else "MISS"
    return resp
