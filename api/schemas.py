"""
Pydantic response models for the JobeAI REST API.

Every endpoint is wrapped in the standard APIResponse envelope so clients
always get a consistent JSON shape regardless of the endpoint.
"""

from typing import Any

from pydantic import BaseModel, Field


# ── Envelope ──────────────────────────────────────────────────────────────────

class ResponseMeta(BaseModel):
    generated_at: str = Field(..., description="ISO-8601 UTC timestamp")
    query_time_ms: float = Field(..., description="Server processing time in ms")
    version: str = Field("1.0", description="API version")
    cache: str = Field("MISS", description="HIT or MISS")

    model_config = {"json_schema_extra": {"example": {
        "generated_at": "2026-03-27T18:00:00Z",
        "query_time_ms": 12.4,
        "version": "1.0",
        "cache": "MISS",
    }}}


class APIResponse(BaseModel):
    success: bool = True
    data: Any
    meta: ResponseMeta


class ErrorResponse(BaseModel):
    success: bool = False
    error: str
    code: int

    model_config = {"json_schema_extra": {"example": {
        "success": False,
        "error": "Invalid API key",
        "code": 401,
    }}}


# ── Health ────────────────────────────────────────────────────────────────────

class HealthData(BaseModel):
    status: str = Field(..., description="ok or degraded")
    db: str = Field(..., description="connected or error message")
    cache_backend: str = Field(..., description="redis or memory")

    model_config = {"json_schema_extra": {"example": {
        "status": "ok",
        "db": "connected",
        "cache_backend": "memory",
    }}}


# ── Analytics ─────────────────────────────────────────────────────────────────

class SkillTrend(BaseModel):
    skill: str
    category: str | None
    this_week: int
    last_week: int
    change_pct: float = Field(..., description="Week-over-week % change")
    direction: str = Field(..., description="rising | falling | stable | new")
    total: int

    model_config = {"json_schema_extra": {"example": {
        "skill": "Python", "category": "language",
        "this_week": 52, "last_week": 41,
        "change_pct": 26.8, "direction": "rising", "total": 310,
    }}}


class TrendingSkillsData(BaseModel):
    role: str | None
    skills: list[SkillTrend]
    total_skills_tracked: int


class SalaryRow(BaseModel):
    title: str
    country: str | None
    seniority: str | None
    avg_min: float | None
    avg_max: float | None
    avg_mid: float | None
    sample_size: int


class SalaryData(BaseModel):
    filters: dict[str, str | None]
    results: list[SalaryRow]
    total_results: int


class DayCount(BaseModel):
    day: str
    new_jobs: int


class SectorVolume(BaseModel):
    sector: str
    total: int
    this_week: int
    last_week: int
    change_pct: float
    direction: str


class MarketTrendsData(BaseModel):
    daily_volume: list[DayCount]
    sectors: list[SectorVolume]
    summary: dict[str, Any]


class LocationPoint(BaseModel):
    location: str
    job_count: int
    remote_count: int
    flexible_count: int
    remote_pct: float | None
    avg_salary: float | None


class LocationsData(BaseModel):
    locations: list[LocationPoint]
    total_locations: int


class SourceFreshness(BaseModel):
    source: str
    last_24h: int
    last_7d: int
    last_30d: int
    total: int


class FreshnessData(BaseModel):
    sources: list[SourceFreshness]
    totals: dict[str, int]


# ── Jobs ──────────────────────────────────────────────────────────────────────

class JobSummary(BaseModel):
    id: int
    title: str
    company: str
    location: str | None
    salary_min: float | None
    salary_max: float | None
    remote_type: str | None
    seniority: str | None
    country: str | None
    source_url: str


class PaginationMeta(BaseModel):
    page: int
    page_size: int
    total: int
    total_pages: int
    has_next: bool
    has_prev: bool


class JobSearchData(BaseModel):
    jobs: list[JobSummary]
    pagination: PaginationMeta


class JobDetail(BaseModel):
    id: int
    title: str
    company: str
    country: str | None
    location: str | None
    description: str | None
    salary_min: float | None
    salary_max: float | None
    remote_type: str | None
    seniority: str | None
    role_category: str | None
    extracted_skills: list[str] | None
    extracted_tools: list[str] | None
    source: str
    source_url: str
    posted_date: str | None
    collected_at: str | None
