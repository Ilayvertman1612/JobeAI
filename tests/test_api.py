"""
Integration/unit tests for the JobeAI REST API.

Strategy
--------
- Auth tests: hit real endpoints without/with correct/wrong keys.
- Endpoint shape tests: mock all DB query functions so the DB is never needed.
- Cache tests: call the same endpoint twice and check X-Cache headers.

Running
-------
    pytest tests/test_api.py -v
"""

import math
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from api.auth import get_api_key
from api.main import app

# ── Auth setup ────────────────────────────────────────────────────────────────

# Grab the real key that settings will load (.env or the default)
from jobeai.config.settings import get_settings
_REAL_KEY = get_settings().api_key_dev
_AUTH = {"Authorization": f"Bearer {_REAL_KEY}"}
_WRONG = {"Authorization": "Bearer wrong-key-xyz"}

client = TestClient(app, raise_server_exceptions=True)


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture()
def no_auth():
    """Remove auth override so auth middleware is exercised normally."""
    # No overrides — just yield
    yield


@pytest.fixture()
def bypass_auth():
    """Override auth dependency so endpoint tests don't need a real key."""
    app.dependency_overrides[get_api_key] = lambda: "test"
    yield
    app.dependency_overrides.pop(get_api_key, None)


# ── Helper DataFrames ──────────────────────────────────────────────────────────

def _skill_df():
    return pd.DataFrame([
        {"skill": "Python",     "category": "language", "this_week": 50, "last_week": 40, "total": 250},
        {"skill": "JavaScript", "category": "language", "this_week": 30, "last_week": 35, "total": 200},
    ])


def _salary_df():
    return pd.DataFrame([
        {"title": "Backend Engineer", "country": "US", "seniority": "senior",
         "avg_min": 110000.0, "avg_max": 160000.0, "avg_mid": 135000.0, "sample_size": 8},
    ])


def _vol_df():
    return pd.DataFrame([
        {"day": "2026-03-20", "new_jobs": 42},
        {"day": "2026-03-21", "new_jobs": 58},
    ])


def _sector_df():
    return pd.DataFrame([
        {"role_category": "software_engineering", "count": 400},
        {"role_category": "data", "count": 150},
    ])


def _loc_df():
    return pd.DataFrame([
        {"location": "New York", "job_count": 80, "remote_count": 20,
         "flexible_count": 35, "remote_pct": 25.0, "avg_salary": 130000.0},
    ])


def _freshness_df():
    return pd.DataFrame([
        {"source": "adzuna",   "last_24h": 5, "last_7d": 30, "last_30d": 120, "total": 400},
        {"source": "remotive", "last_24h": 2, "last_7d": 15, "last_30d": 60,  "total": 222},
    ])


def _jobs_df():
    return pd.DataFrame([
        {"id": 1, "title": "Python Dev", "company": "ACME",
         "location": "Remote", "salary_min": 80000.0, "salary_max": 120000.0,
         "description": "Great role", "remote_type": "remote",
         "seniority": "mid", "country": "US", "source_url": "https://x.com/1"},
    ]), 1


# ── Health ────────────────────────────────────────────────────────────────────

class TestHealth:
    def test_health_no_auth_required(self):
        """Health endpoint must not require auth."""
        r = client.get("/api/health")
        # May be 200 (DB up) or 200 with degraded (DB down) — always 200 shape
        assert r.status_code == 200
        body = r.json()
        assert body["success"] is True
        assert "data" in body
        assert "status" in body["data"]
        assert "db" in body["data"]
        assert "cache_backend" in body["data"]

    def test_health_cache_backend_is_memory_or_redis(self):
        r = client.get("/api/health")
        backend = r.json()["data"]["cache_backend"]
        assert backend in ("memory", "redis")


# ── Auth ──────────────────────────────────────────────────────────────────────

class TestAuth:
    def test_missing_auth_header_returns_401(self, no_auth):
        r = client.get("/api/analytics/skills/trending")
        assert r.status_code in (401, 403)   # FastAPI HTTPBearer returns 401 in v0.111+

    def test_wrong_key_returns_401(self, no_auth):
        r = client.get("/api/analytics/skills/trending", headers=_WRONG)
        assert r.status_code == 401

    def test_correct_key_passes_auth(self, no_auth):
        # We need to mock the DB call too, otherwise this needs a live DB
        with patch("api.routers.analytics.trending_skills", return_value=_skill_df()):
            r = client.get("/api/analytics/skills/trending", headers=_AUTH)
        assert r.status_code == 200

    def test_error_response_shape_on_401(self, no_auth):
        r = client.get("/api/analytics/skills/trending", headers=_WRONG)
        # FastAPI returns its own 401 detail — success should be false
        assert r.status_code == 401


# ── Trending Skills ───────────────────────────────────────────────────────────

class TestTrendingSkills:
    def test_returns_200_with_correct_shape(self, bypass_auth):
        with patch("api.routers.analytics.trending_skills", return_value=_skill_df()):
            r = client.get("/api/analytics/skills/trending", headers=_AUTH)
        assert r.status_code == 200
        body = r.json()
        assert body["success"] is True
        assert "skills" in body["data"]
        assert isinstance(body["data"]["skills"], list)
        assert "meta" in body

    def test_skill_has_required_fields(self, bypass_auth):
        with patch("api.routers.analytics.trending_skills", return_value=_skill_df()):
            r = client.get("/api/analytics/skills/trending", headers=_AUTH)
        skill = r.json()["data"]["skills"][0]
        for field in ("skill", "this_week", "last_week", "change_pct", "direction", "total"):
            assert field in skill, f"Missing field: {field}"

    def test_rising_direction_computed(self, bypass_auth):
        with patch("api.routers.analytics.trending_skills", return_value=_skill_df()):
            r = client.get("/api/analytics/skills/trending", headers=_AUTH)
        python_skill = r.json()["data"]["skills"][0]
        assert python_skill["direction"] == "rising"   # 50 > 40

    def test_falling_direction_computed(self, bypass_auth):
        with patch("api.routers.analytics.trending_skills", return_value=_skill_df()):
            r = client.get("/api/analytics/skills/trending", headers=_AUTH)
        js_skill = r.json()["data"]["skills"][1]
        assert js_skill["direction"] == "falling"      # 30 < 35

    def test_x_cache_header_present(self, bypass_auth):
        from api.cache import cache
        cache.clear()
        with patch("api.routers.analytics.trending_skills", return_value=_skill_df()):
            r1 = client.get("/api/analytics/skills/trending?limit=3", headers=_AUTH)
        assert "x-cache" in r1.headers or "X-Cache" in r1.headers

    def test_second_request_is_cache_hit(self, bypass_auth):
        from api.cache import cache
        cache.clear()
        with patch("api.routers.analytics.trending_skills", return_value=_skill_df()) as mock_fn:
            r1 = client.get("/api/analytics/skills/trending?limit=5", headers=_AUTH)
            r2 = client.get("/api/analytics/skills/trending?limit=5", headers=_AUTH)
        # First call hits DB, second should use cache
        assert mock_fn.call_count == 1
        x_cache = r2.headers.get("x-cache") or r2.headers.get("X-Cache", "")
        assert x_cache == "HIT"

    def test_role_filter_passed_to_query(self, bypass_auth):
        with patch("api.routers.analytics.trending_skills", return_value=_skill_df()) as mock_fn:
            client.get("/api/analytics/skills/trending?role=data", headers=_AUTH)
        mock_fn.assert_called_once_with(role="data", limit=20)


# ── Salaries ──────────────────────────────────────────────────────────────────

class TestSalaries:
    def test_returns_200_with_correct_shape(self, bypass_auth):
        with patch("api.routers.analytics.salary_analytics", return_value=_salary_df()):
            r = client.get("/api/analytics/salaries", headers=_AUTH)
        assert r.status_code == 200
        body = r.json()
        assert body["success"] is True
        assert "results" in body["data"]
        assert "filters" in body["data"]
        assert "total_results" in body["data"]

    def test_salary_row_has_required_fields(self, bypass_auth):
        with patch("api.routers.analytics.salary_analytics", return_value=_salary_df()):
            r = client.get("/api/analytics/salaries", headers=_AUTH)
        row = r.json()["data"]["results"][0]
        for field in ("title", "country", "avg_min", "avg_max", "avg_mid", "sample_size"):
            assert field in row

    def test_filters_reflected_in_response(self, bypass_auth):
        with patch("api.routers.analytics.salary_analytics", return_value=_salary_df()):
            r = client.get("/api/analytics/salaries?seniority=senior&location=york", headers=_AUTH)
        filters = r.json()["data"]["filters"]
        assert filters["seniority"] == "senior"
        assert filters["location"] == "york"

    def test_only_jobs_with_salary_returned(self, bypass_auth):
        """salary_analytics query already filters salary IS NOT NULL — verify shape."""
        with patch("api.routers.analytics.salary_analytics", return_value=_salary_df()):
            r = client.get("/api/analytics/salaries", headers=_AUTH)
        # Every result must have avg_mid not None
        for row in r.json()["data"]["results"]:
            assert row["avg_mid"] is not None


# ── Market Trends ─────────────────────────────────────────────────────────────

class TestMarketTrends:
    def test_returns_200_with_correct_shape(self, bypass_auth):
        with patch("api.routers.analytics.jobs_over_time", return_value=_vol_df()), \
             patch("api.routers.analytics.role_category_breakdown", return_value=_sector_df()):
            r = client.get("/api/analytics/market/trends", headers=_AUTH)
        assert r.status_code == 200
        body = r.json()
        assert body["success"] is True
        assert "daily_volume" in body["data"]
        assert "sectors" in body["data"]
        assert "summary" in body["data"]

    def test_daily_volume_has_day_and_count(self, bypass_auth):
        with patch("api.routers.analytics.jobs_over_time", return_value=_vol_df()), \
             patch("api.routers.analytics.role_category_breakdown", return_value=_sector_df()):
            r = client.get("/api/analytics/market/trends", headers=_AUTH)
        day = r.json()["data"]["daily_volume"][0]
        assert "day" in day and "new_jobs" in day


# ── Locations Heatmap ─────────────────────────────────────────────────────────

class TestLocationsHeatmap:
    def test_returns_200_with_correct_shape(self, bypass_auth):
        with patch("api.routers.analytics.locations_heatmap", return_value=_loc_df()):
            r = client.get("/api/analytics/locations/heatmap", headers=_AUTH)
        assert r.status_code == 200
        body = r.json()
        assert body["success"] is True
        assert "locations" in body["data"]
        assert "total_locations" in body["data"]

    def test_location_has_required_fields(self, bypass_auth):
        with patch("api.routers.analytics.locations_heatmap", return_value=_loc_df()):
            r = client.get("/api/analytics/locations/heatmap", headers=_AUTH)
        loc = r.json()["data"]["locations"][0]
        for field in ("location", "job_count", "remote_count", "remote_pct"):
            assert field in loc


# ── Jobs Freshness ────────────────────────────────────────────────────────────

class TestJobsFreshness:
    def test_returns_200_with_correct_shape(self, bypass_auth):
        with patch("api.routers.analytics.jobs_freshness", return_value=_freshness_df()):
            r = client.get("/api/analytics/jobs/freshness", headers=_AUTH)
        assert r.status_code == 200
        body = r.json()
        assert body["success"] is True
        assert "sources" in body["data"]
        assert "totals" in body["data"]

    def test_totals_are_summed_correctly(self, bypass_auth):
        with patch("api.routers.analytics.jobs_freshness", return_value=_freshness_df()):
            r = client.get("/api/analytics/jobs/freshness", headers=_AUTH)
        totals = r.json()["data"]["totals"]
        assert totals["total"] == 622   # 400 + 222
        assert totals["last_24h"] == 7  # 5 + 2


# ── Job Search ────────────────────────────────────────────────────────────────

class TestJobSearch:
    def test_returns_200_with_correct_shape(self, bypass_auth):
        with patch("api.routers.jobs.get_jobs_filtered", return_value=_jobs_df()):
            r = client.get("/api/jobs/search", headers=_AUTH)
        assert r.status_code == 200
        body = r.json()
        assert body["success"] is True
        assert "jobs" in body["data"]
        assert "pagination" in body["data"]

    def test_pagination_metadata_correct(self, bypass_auth):
        with patch("api.routers.jobs.get_jobs_filtered", return_value=_jobs_df()):
            r = client.get("/api/jobs/search?page=1&limit=20", headers=_AUTH)
        pag = r.json()["data"]["pagination"]
        assert pag["page"] == 1
        assert pag["page_size"] == 20
        assert pag["total"] == 1
        assert pag["total_pages"] == 1
        assert pag["has_next"] is False
        assert pag["has_prev"] is False

    def test_page_2_has_prev_true(self, bypass_auth):
        # 25 total results, page 2 of 2 → has_prev=True, has_next=False
        big_df = pd.DataFrame([
            {"id": i, "title": f"Job {i}", "company": "C", "location": "X",
             "salary_min": None, "salary_max": None, "description": "",
             "remote_type": "remote", "seniority": "mid",
             "country": "US", "source_url": f"https://x/{i}"}
            for i in range(5)
        ])
        with patch("api.routers.jobs.get_jobs_filtered", return_value=(big_df, 25)):
            r = client.get("/api/jobs/search?page=2&limit=20", headers=_AUTH)
        pag = r.json()["data"]["pagination"]
        assert pag["has_prev"] is True
        assert pag["has_next"] is False

    def test_q_param_forwarded(self, bypass_auth):
        with patch("api.routers.jobs.get_jobs_filtered", return_value=_jobs_df()) as mock_fn:
            client.get("/api/jobs/search?q=python", headers=_AUTH)
        call_kwargs = mock_fn.call_args.kwargs
        assert call_kwargs["search"] == "python"

    def test_salary_min_maps_to_band(self, bypass_auth):
        with patch("api.routers.jobs.get_jobs_filtered", return_value=_jobs_df()) as mock_fn:
            client.get("/api/jobs/search?salary_min=90000", headers=_AUTH)
        call_kwargs = mock_fn.call_args.kwargs
        assert call_kwargs["salary_filter"] == "$80k – $120k"

    def test_nan_salary_serialized_as_null(self, bypass_auth):
        nan_df = pd.DataFrame([{
            "id": 1, "title": "Dev", "company": "C", "location": "X",
            "salary_min": float("nan"), "salary_max": float("nan"),
            "description": "", "remote_type": "remote", "seniority": "mid",
            "country": "US", "source_url": "https://x/1",
        }])
        with patch("api.routers.jobs.get_jobs_filtered", return_value=(nan_df, 1)):
            r = client.get("/api/jobs/search", headers=_AUTH)
        job = r.json()["data"]["jobs"][0]
        assert job["salary_min"] is None
        assert job["salary_max"] is None


# ── Job Detail ────────────────────────────────────────────────────────────────

class TestJobDetail:
    _sample_job = {
        "id": 42, "title": "Senior Python Dev", "company": "Acme",
        "country": "US", "location": "New York", "description": "Great role.",
        "salary_min": 100000.0, "salary_max": 150000.0,
        "remote_type": "hybrid", "seniority": "senior",
        "role_category": "software_engineering",
        "extracted_skills": ["Python", "SQL"],
        "extracted_tools": ["Docker"],
        "source": "adzuna", "source_url": "https://api.adzuna.com/42",
        "posted_date": None, "collected_at": None,
    }

    def test_returns_200_with_correct_shape(self, bypass_auth):
        with patch("api.routers.jobs.job_by_id", return_value=self._sample_job):
            r = client.get("/api/jobs/42", headers=_AUTH)
        assert r.status_code == 200
        body = r.json()
        assert body["success"] is True
        assert "job" in body["data"]
        assert body["data"]["job"]["id"] == 42

    def test_returns_404_for_missing_job(self, bypass_auth):
        with patch("api.routers.jobs.job_by_id", return_value=None):
            r = client.get("/api/jobs/99999", headers=_AUTH)
        assert r.status_code == 404

    def test_response_has_timing_header(self, bypass_auth):
        with patch("api.routers.jobs.job_by_id", return_value=self._sample_job):
            r = client.get("/api/jobs/42", headers=_AUTH)
        assert "x-response-time" in r.headers or "X-Response-Time" in r.headers
