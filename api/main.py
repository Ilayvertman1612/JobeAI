"""
JobeAI REST API — FastAPI entry point.

Start with:
    python run_api.py
    # or
    uvicorn api.main:app --reload --port 8001

Docs:
    http://localhost:8001/docs   (Swagger UI)
    http://localhost:8001/redoc  (ReDoc)
"""

import logging
import time

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from api.routers import analytics, health, jobs

logger = logging.getLogger(__name__)

# ── App factory ────────────────────────────────────────────────────────────────

app = FastAPI(
    title="JobeAI Market Intelligence API",
    description=(
        "Real-time job market data from Adzuna, Remotive, The Muse, and Reed.\n\n"
        "**Authentication:** All endpoints (except `/api/health`) require a Bearer token.\n"
        "```\nAuthorization: Bearer <API_KEY_DEV>\n```\n\n"
        "Get your key from `.env` → `API_KEY_DEV`."
    ),
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    contact={"name": "JobeAI", "url": "https://github.com/jobeai"},
    license_info={"name": "Private"},
)

# ── CORS ───────────────────────────────────────────────────────────────────────

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],         # tighten in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Cache", "X-Response-Time"],
)

# ── Timing middleware ──────────────────────────────────────────────────────────

@app.middleware("http")
async def add_timing_header(request: Request, call_next):
    t0 = time.monotonic()
    response = await call_next(request)
    ms = round((time.monotonic() - t0) * 1000, 2)
    response.headers["X-Response-Time"] = f"{ms}ms"
    logger.debug("%s %s → %s (%.1fms)", request.method, request.url.path,
                 response.status_code, ms)
    return response

# ── Global error handler ───────────────────────────────────────────────────────

@app.exception_handler(404)
async def not_found_handler(request: Request, exc):
    return JSONResponse(
        status_code=404,
        content={"success": False, "error": "Not found", "code": 404},
    )


@app.exception_handler(500)
async def server_error_handler(request: Request, exc):
    logger.exception("Unhandled error: %s", exc)
    return JSONResponse(
        status_code=500,
        content={"success": False, "error": "Internal server error", "code": 500},
    )

# ── Routers ────────────────────────────────────────────────────────────────────

app.include_router(health.router)
app.include_router(analytics.router)
app.include_router(jobs.router)
