"""Typed gateway configuration."""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Environment-backed settings with a credential-free local default."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    production_rag_url: str = ""
    agentic_rag_url: str = ""
    mao_url: str = ""
    repomind_url: str = ""
    gateway_api_keys: str = "dev-local"
    gateway_rate_limit: str = "30/min"
    gateway_max_body_bytes: int = Field(default=1_048_576, ge=1)
    gateway_upstream_timeout_seconds: float = Field(default=1.0, gt=0)
    gateway_journal_capacity: int = Field(default=200, ge=1, le=10_000)
    gateway_redis_url: str = ""


@lru_cache
def get_settings() -> Settings:
    """Return process settings once per application process."""

    return Settings()
