"""Typed gateway configuration.

Every optional capability is off unless the environment turns it on, and "off" is spelled the
same way for all of them: an empty string. The four upstream URLs, the Redis limiter, and the
OTel exporter all default to unset, which is exactly what the public deployment runs. Nothing
in this repository — including ``.env.example`` — carries a value for any of them; a URL
committed "just for convenience" is how a demo quietly starts claiming it runs four systems.
"""

from functools import lru_cache
from typing import Final
from urllib.parse import urlsplit

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

UPSTREAM_FIELDS: Final[tuple[str, ...]] = (
    "production_rag_url",
    "agentic_rag_url",
    "mao_url",
    "repomind_url",
)
_ALLOWED_SCHEMES: Final[frozenset[str]] = frozenset({"http", "https"})


class Settings(BaseSettings):
    """Environment-backed settings with a credential-free local default."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    production_rag_url: str = ""
    agentic_rag_url: str = ""
    mao_url: str = ""
    repomind_url: str = ""
    gateway_api_keys: str = "dev-local"
    gateway_rate_limit: str = "30/min"
    # Committed free-path policy (30/min). Blank disables the file and uses gateway_rate_limit.
    gateway_quota_policy_path: str = "config/quota_policy.json"
    gateway_max_body_bytes: int = Field(default=1_048_576, ge=1)
    gateway_upstream_timeout_seconds: float = Field(default=1.0, gt=0)
    gateway_journal_capacity: int = Field(default=200, ge=1, le=10_000)
    gateway_redis_url: str = ""
    gateway_otel: bool = False

    @field_validator(*UPSTREAM_FIELDS, mode="after")
    @classmethod
    def _validate_upstream_url(cls, value: str, /) -> str:
        """Accept an empty value or an absolute HTTP(S) base URL, and nothing between.

        A typo like ``127.0.0.1:8000`` would otherwise pass configuration and only surface as a
        confusing 502 per request. Empty stays empty: that is ``unconfigured``, not an error.
        A scheme with no hostname (``http://``, ``http://:8000``) is also rejected.
        """

        candidate = value.strip()
        if not candidate:
            return ""
        parsed = urlsplit(candidate)
        if parsed.scheme.lower() not in _ALLOWED_SCHEMES or not parsed.hostname:
            raise ValueError(
                "Upstream URLs must be absolute and start with http:// or https://, "
                "include a hostname, or be empty to leave the service unconfigured."
            )
        return candidate.rstrip("/")

    def configured_upstreams(self) -> tuple[str, ...]:
        """Return the upstream fields that actually have a URL."""

        return tuple(field for field in UPSTREAM_FIELDS if getattr(self, field))


@lru_cache
def get_settings() -> Settings:
    """Return process settings once per application process."""

    return Settings()
