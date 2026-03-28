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

    # The Muse API (optional — raises rate limits when set)
    # Free key: https://www.themuse.com/developers
    themuse_api_key: str = ""

    # Reed.co.uk API (required to use ReedCollector)
    # Free key: https://www.reed.co.uk/developers/jobseeker
    reed_api_key: str = ""

    # Pipeline behaviour
    ingestion_pages_per_query: int = 3

    # REST API — dev key (change in production)
    api_key_dev: str = "dev-only-insecure-key-change-me"

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached Settings instance. Call this everywhere instead of
    instantiating Settings() directly — ensures the .env file is only parsed once."""
    return Settings()
