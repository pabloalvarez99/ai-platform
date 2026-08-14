"""Quota policy as data: per-key fixed-window limits loaded from a committed file.

The free-path default is 30 requests per 60 seconds per API key — the same guarantee
``GATEWAY_RATE_LIMIT=30/min`` always meant. Making it a file means a reviewer can read the
policy without grepping env defaults, and characterization tests freeze that equivalence.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from pydantic import BaseModel, Field, field_validator

SUPPORTED_SCHEMA_VERSION: Final[int] = 1
DEFAULT_POLICY_RELATIVE: Final[str] = "config/quota_policy.json"


class QuotaPolicyDocument(BaseModel):
    """Validated on-disk quota policy (schema_version 1)."""

    schema_version: int = Field(ge=1)
    window_seconds: float = Field(gt=0)
    default_limit: int = Field(ge=1)
    keys: dict[str, int] = Field(default_factory=dict)
    notes: str = ""

    @field_validator("schema_version")
    @classmethod
    def _supported_schema(cls, value: int) -> int:
        if value != SUPPORTED_SCHEMA_VERSION:
            raise ValueError(
                f"Unsupported quota policy schema_version {value}; "
                f"supported: {SUPPORTED_SCHEMA_VERSION}"
            )
        return value

    @field_validator("keys")
    @classmethod
    def _positive_per_key_limits(cls, value: Mapping[str, int]) -> dict[str, int]:
        cleaned: dict[str, int] = {}
        for key, limit in value.items():
            name = key.strip()
            if not name:
                raise ValueError("Quota policy key names must be non-empty.")
            if int(limit) < 1:
                raise ValueError(f"Quota limit for {name!r} must be >= 1.")
            cleaned[name] = int(limit)
        return cleaned


@dataclass(frozen=True)
class QuotaPolicy:
    """Runtime policy used by the in-memory (and optionally Redis) limiter."""

    schema_version: int
    window_seconds: float
    default_limit: int
    keys: Mapping[str, int]
    source_path: str | None = None

    def limit_for(self, identity: str) -> int:
        """Return the per-window request budget for one presented API key."""

        return int(self.keys.get(identity, self.default_limit))

    def as_rate_spec(self) -> str:
        """Express the default as a GATEWAY_RATE_LIMIT-style string for Redis backends."""

        seconds = self.window_seconds
        if seconds == 1.0:
            return f"{self.default_limit}/second"
        if seconds == 60.0:
            return f"{self.default_limit}/min"
        if seconds == 3600.0:
            return f"{self.default_limit}/hour"
        # Fixed-window limiter still accepts any window via from_policy; Redis path
        # falls back to minute units when the window is non-standard.
        return f"{self.default_limit}/min"


def repo_root() -> Path:
    """Return the repository root (parent of ``src/``)."""

    return Path(__file__).resolve().parents[2]


def default_policy_path() -> Path:
    """Path to the committed free-path policy file."""

    return repo_root() / DEFAULT_POLICY_RELATIVE


def load_quota_policy(path: str | Path | None = None) -> QuotaPolicy | None:
    """Load a policy file, or return None when the path is empty.

    Empty / None path means "use GATEWAY_RATE_LIMIT alone". A configured path that does
    not exist or fails validation raises — fail closed to a broken deploy rather than
    silently unlimited. Relative paths resolve against the repository root.
    """

    if path is None:
        return None
    text = str(path).strip()
    if not text:
        return None
    candidate = Path(text)
    if not candidate.is_absolute():
        candidate = repo_root() / candidate
    if not candidate.is_file():
        raise FileNotFoundError(f"Quota policy file not found: {candidate}")

    raw = json.loads(candidate.read_text(encoding="utf-8"))
    document = QuotaPolicyDocument.model_validate(raw)
    return QuotaPolicy(
        schema_version=document.schema_version,
        window_seconds=float(document.window_seconds),
        default_limit=int(document.default_limit),
        keys=dict(document.keys),
        source_path=str(candidate.resolve()),
    )
