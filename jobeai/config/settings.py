from functools import lru_cache

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Database — loaded from DATABASE_URL env var
    database_url: str

    # Adzuna API
    adzuna_app_id: str
    adzuna_app_key: str

    # OpenAI (optional — required only for AI skill extraction)
    openai_api_key: str = ""

    # Anthropic (optional — required only for batch AI extraction)
    anthropic_api_key: str = ""

    # The Muse API (optional — raises rate limits when set)
    # Free key: https://www.themuse.com/developers
    themuse_api_key: str = ""

    # Reed.co.uk API (required to use ReedCollector)
    # Free key: https://www.reed.co.uk/developers/jobseeker
    reed_api_key: str = ""

    # Pipeline behaviour
    ingestion_pages_per_query: int = 3
    arbeitnow_pages: int = 5  # pages to fetch per run (100 jobs/page)

    # REST API — dev key (change in production)
    api_key_dev: str = "dev-only-insecure-key-change-me"

    # Dashboard caching
    cache_ttl_seconds: int = 300   # 5-min default for all heavy queries
    cache_ttl_fast:    int = 60    # 1-min for lightweight / frequently changing data
    cache_ttl_slow:    int = 3600   # 1-hour for expensive AI-impact aggregates

    # Salary filter thresholds (used in get_jobs_filtered and browse UI)
    salary_brackets: list[int] = [0, 80_000, 120_000, 160_000]

    # Salary data quality guards (exclude hourly rates / bad data)
    salary_min_floor:   int = 5_000
    salary_max_ceiling: int = 400_000

    # Default list sizes for analytics
    top_skills_default:    int = 15
    top_companies_default: int = 15

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8", "arbitrary_types_allowed": True}


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached Settings instance. Call this everywhere instead of
    instantiating Settings() directly — ensures the .env file is only parsed once."""
    return Settings()


# ── Data quality constants (mirrors Settings defaults) ─────────────────────
SALARY_MIN_FLOOR      = 5_000
SALARY_MAX_CEILING    = 400_000
CACHE_TTL_DEFAULT     = 300
CACHE_TTL_SLOW        = 3600
TOP_SKILLS_DEFAULT    = 15
TOP_COMPANIES_DEFAULT = 15
