"""Application configuration via Pydantic BaseSettings.

All environment variables are declared here. Never call os.environ
directly anywhere in the codebase — import `settings` instead.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import AnyHttpUrl, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── Application ────────────────────────────────────────────────────
    environment: Literal["development", "production", "test"] = "development"
    debug: bool = False
    api_prefix: str = "/api/v1"
    cors_origins: list[str] = ["http://localhost:5173", "http://localhost:3000"]

    # ── Database ────────────────────────────────────────────────────────
    database_url: str = "postgresql+asyncpg://wealth:wealthpass@localhost:5432/wealthdb"

    @property
    def sync_database_url(self) -> str:
        """Synchronous URL for Alembic (uses psycopg2 dialect)."""
        return self.database_url.replace("postgresql+asyncpg://", "postgresql://")

    # ── Redis ────────────────────────────────────────────────────────────
    redis_url: str = "redis://localhost:6379/0"

    # ── Security ─────────────────────────────────────────────────────────
    jwt_secret_key: str = "INSECURE_DEV_KEY_CHANGE_IN_PRODUCTION"
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 15
    jwt_refresh_token_expire_days: int = 7

    # ── Market Data ───────────────────────────────────────────────────────
    fred_api_key: str = ""
    risk_free_rate_fallback: float = 0.0525  # 5.25% T-bill fallback

    # ── News ─────────────────────────────────────────────────────────────
    finnhub_api_key: str = ""

    # ── LLM Providers ────────────────────────────────────────────────────
    ollama_base_url: str = "http://localhost:11434"
    ollama_default_model: str = "llama3.2"
    openai_api_key: str = ""
    anthropic_api_key: str = ""
    gemini_api_key: str = ""

    # ── Reports ───────────────────────────────────────────────────────────
    report_storage_path: str = "./report_storage"

    # ── ARQ Worker ────────────────────────────────────────────────────────
    arq_max_jobs: int = 10
    arq_job_timeout: int = 300  # seconds

    # ── Rate Limiting ─────────────────────────────────────────────────────
    rate_limit_auth_per_minute: int = 10
    rate_limit_default_per_minute: int = 100
    rate_limit_analysis_per_minute: int = 5
    rate_limit_advisor_per_minute: int = 20

    @field_validator("jwt_secret_key")
    @classmethod
    def validate_jwt_secret(cls, v: str) -> str:
        if v == "INSECURE_DEV_KEY_CHANGE_IN_PRODUCTION":
            import warnings
            warnings.warn(
                "JWT_SECRET_KEY is using the insecure development default. "
                "Set a proper secret in production.",
                stacklevel=2,
            )
        return v


@lru_cache
def get_settings() -> Settings:
    """Return the cached Settings singleton."""
    return Settings()


# Module-level singleton — import this everywhere
settings: Settings = get_settings()
