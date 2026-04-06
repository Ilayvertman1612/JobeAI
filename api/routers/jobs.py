"""
Job endpoints — all require Bearer auth.

GET /api/jobs/search      Full-text search with filters + pagination
GET /api/jobs/{job_id}    Single job detail
"""

import math
import time
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import JSONResponse

from api.auth import get_api_key
from jobeai.analytics.queries import get_jobs_filtered, job_by_id

router = APIRouter(prefix="/api/jobs", tags=["Jobs"])


# ── Helpers ───────────────────────────────────────────────────────────────────

def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _clean(val: Any) -> Any:
    if isinstance(val, float) and math.isnan(val):
        return None
    return val


def _envelope(data: Any, start: float) -> dict:
    return {
        "success": True,
        "data": data,
        "meta": {
            "generated_at": _now_iso(),
            "query_time_ms": round((time.monotonic() - start) * 1000, 2),
            "version": "1.0",
        },
    }


# ── GET /api/jobs/search ──────────────────────────────────────────────────────

@router.get(
    "/search",
    summary="Search jobs",
    description=(
        "Full-text job search across title, company, location, and description. "
        "Supports filters for remote type, seniority, salary range, and country. "
        "Returns paginated results with total count."
    ),
    responses={
        200: {"description": "Paginated list of matching jobs"},
        401: {"description": "Invalid API key"},
    },
)
async def search_jobs(
    q: str | None = Query(None, description="Search term (matches title, company, location, description)"),
    country: str | None = Query(None, description="Country code e.g. US, GB"),
    remote: str | None = Query(
        None,
        description="remote | hybrid | onsite",
        alias="remote",
    ),
    seniority: str | None = Query(None, description="junior | mid | senior | lead | director"),
    salary_min: int | None = Query(None, description="Minimum salary floor (maps to salary range bands)"),
    sort: str = Query("newest", description="newest | salary_high | salary_low"),
    page: int = Query(1, ge=1, description="Page number (1-based)"),
    limit: int = Query(20, ge=1, le=100, description="Results per page"),
    _key: str = Depends(get_api_key),
) -> JSONResponse:
    t0 = time.monotonic()

    # Map salary_min to internal salary_filter bands
    salary_filter = ""
    if salary_min is not None:
        if salary_min >= 160_000:
            salary_filter = "$160k+"
        elif salary_min >= 120_000:
            salary_filter = "$120k – $160k"
        elif salary_min >= 80_000:
            salary_filter = "$80k – $120k"
        else:
            salary_filter = "Under $80k"

    df, total = get_jobs_filtered(
        search=q or "",
        country=country or "",
        remote_type=remote or "",
        seniority=seniority or "",
        salary_filter=salary_filter,
        sort_by=sort,
        page=page,
        page_size=limit,
    )

    jobs = [
        {k: _clean(v) for k, v in row.items()}
        for row in df.to_dict("records")
    ]

    total_pages = max(1, math.ceil(total / limit))
    pagination = {
        "page":        page,
        "page_size":   limit,
        "total":       total,
        "total_pages": total_pages,
        "has_next":    page < total_pages,
        "has_prev":    page > 1,
    }

    return JSONResponse(_envelope({"jobs": jobs, "pagination": pagination}, t0))


# ── GET /api/jobs/{job_id} ────────────────────────────────────────────────────

@router.get(
    "/{job_id}",
    summary="Job detail",
    description="Return full detail for a single job by its database ID.",
    responses={
        200: {"description": "Job detail"},
        404: {"description": "Job not found"},
    },
)
async def get_job(
    job_id: int,
    _key: str = Depends(get_api_key),
) -> JSONResponse:
    t0 = time.monotonic()
    row = job_by_id(job_id)

    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Job {job_id} not found",
        )

    job = {
        k: (_clean(v) if not hasattr(v, "isoformat") else v.isoformat())
        for k, v in row.items()
    }

    return JSONResponse(_envelope({"job": job}, t0))
