"""GET /api/health — no authentication required."""

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from api.cache import cache

router = APIRouter(tags=["Health"])


@router.get(
    "/api/health",
    summary="Health check",
    description="Checks DB connectivity and cache backend. No auth required.",
    responses={200: {"description": "Service is healthy"}},
)
async def health() -> JSONResponse:
    db_status = "connected"
    try:
        from jobeai.db.session import get_engine
        with get_engine().connect() as conn:
            conn.execute(__import__("sqlalchemy").text("SELECT 1"))
    except Exception as exc:
        db_status = str(exc)[:120]

    return JSONResponse({
        "success": True,
        "data": {
            "status": "ok" if db_status == "connected" else "degraded",
            "db": db_status,
            "cache_backend": cache.backend,
        },
        "meta": {"version": "1.0"},
    })
