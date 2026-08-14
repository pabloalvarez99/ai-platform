"""Rate limiting behind one protocol, with an in-memory default.

Two backends, one contract. ``InMemoryLimiter`` is what the free path runs: a fixed window per
key held in this process's memory, dependency-free and deterministic in tests.
``gateway.redis_limiter.RedisLimiter`` is the opt-in multi-instance story and is never imported
unless ``GATEWAY_REDIS_URL`` is set.

``consume`` is asynchronous even though the in-memory implementation never awaits anything. A
protocol that only fits the synchronous backend would have to be widened later, and widening it
after callers exist means touching every call site; the memory implementation paying an
already-scheduled coroutine is the cheaper side of that trade. See
`ADR-0002 <../../docs/adr/0002-rate-limiter-backend.md>`_.
"""

import math
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from threading import Lock
from typing import Final, Protocol, runtime_checkable

from fastapi import Depends, Request

from gateway.auth import require_api_key
from gateway.errors import rate_limited
from gateway.quota_policy import QuotaPolicy

_RATE_PATTERN: Final[re.Pattern[str]] = re.compile(
    r"^\s*(?P<limit>[1-9]\d*)\s*/\s*(?P<unit>second|minute|hour|sec|min|hr|s|m|h)\s*$",
    re.IGNORECASE,
)
_WINDOW_SECONDS: Final[dict[str, float]] = {
    "second": 1.0,
    "sec": 1.0,
    "s": 1.0,
    "minute": 60.0,
    "min": 60.0,
    "m": 60.0,
    "hour": 3_600.0,
    "hr": 3_600.0,
    "h": 3_600.0,
}


def parse_spec(spec: str) -> tuple[int, float]:
    """Parse values such as ``30/min`` into ``(limit, window_seconds)``."""

    match = _RATE_PATTERN.fullmatch(spec)
    if match is None:
        raise ValueError("GATEWAY_RATE_LIMIT must look like '30/min'.")
    return int(match.group("limit")), _WINDOW_SECONDS[match.group("unit").lower()]


@dataclass(frozen=True)
class RateLimitDecision:
    """Result of consuming one request from a window."""

    allowed: bool
    retry_after: int


@dataclass(frozen=True)
class LimiterDescription:
    """What a limiter is and how far its answer reaches.

    ``scope`` is the honest part. ``process`` means the window is only shared by requests that
    happen to land on the same instance; ``deployment`` means every instance consults the same
    store. ``/metrics`` publishes this so nobody has to infer the guarantee from the docs.
    """

    backend: str
    limit: int
    window_seconds: float
    scope: str

    def as_dict(self) -> dict[str, object]:
        """Return the description as plain JSON-ready data."""

        return {
            "backend": self.backend,
            "limit": self.limit,
            "window_seconds": self.window_seconds,
            "scope": self.scope,
        }


@runtime_checkable
class RateLimiter(Protocol):
    """The contract every limiter backend satisfies."""

    async def consume(self, identity: str) -> RateLimitDecision:
        """Consume one slot for ``identity`` and report when it may retry."""
        ...

    def describe(self) -> LimiterDescription:
        """Return the backend, the configured window, and how far it reaches."""
        ...


@dataclass
class _Window:
    started_at: float
    count: int


class InMemoryLimiter:
    """Bound requests per API key inside one process, without external infrastructure."""

    def __init__(
        self,
        limit: int,
        window_seconds: float,
        *,
        clock: Callable[[], float] = time.monotonic,
        per_key_limits: dict[str, int] | None = None,
        policy_schema_version: int | None = None,
    ) -> None:
        self.limit = limit
        self.window_seconds = window_seconds
        self._clock = clock
        self._per_key_limits = dict(per_key_limits or {})
        self.policy_schema_version = policy_schema_version
        self._windows: dict[str, _Window] = {}
        self._lock = Lock()

    @classmethod
    def from_spec(
        cls, spec: str, *, clock: Callable[[], float] = time.monotonic
    ) -> "InMemoryLimiter":
        """Build a limiter from values such as ``30/min`` or ``2/second``."""

        limit, window_seconds = parse_spec(spec)
        return cls(limit, window_seconds, clock=clock)

    @classmethod
    def from_policy(
        cls, policy: QuotaPolicy, *, clock: Callable[[], float] = time.monotonic
    ) -> "InMemoryLimiter":
        """Build a limiter whose default and per-key budgets come from policy data."""

        return cls(
            policy.default_limit,
            policy.window_seconds,
            clock=clock,
            per_key_limits=dict(policy.keys),
            policy_schema_version=policy.schema_version,
        )

    def limit_for(self, identity: str) -> int:
        """Return the configured per-window budget for one presented API key."""

        return self._per_key_limits.get(identity, self.limit)

    def consume_now(self, identity: str) -> RateLimitDecision:
        """Consume a slot synchronously; the async ``consume`` wraps this."""

        now = self._clock()
        limit = self.limit_for(identity)
        with self._lock:
            window = self._windows.get(identity)
            if window is None or now - window.started_at >= self.window_seconds:
                self._windows[identity] = _Window(started_at=now, count=1)
                return RateLimitDecision(allowed=True, retry_after=0)
            if window.count < limit:
                window.count += 1
                return RateLimitDecision(allowed=True, retry_after=0)
            retry_after = max(1, math.ceil(self.window_seconds - (now - window.started_at)))
            return RateLimitDecision(allowed=False, retry_after=retry_after)

    async def consume(self, identity: str) -> RateLimitDecision:
        """Consume one slot for ``identity``."""

        return self.consume_now(identity)

    def describe(self) -> LimiterDescription:
        """Report an in-memory window that reaches exactly one process."""

        return LimiterDescription(
            backend="memory",
            limit=self.limit,
            window_seconds=self.window_seconds,
            scope="process",
        )


def build_rate_limiter(
    spec: str,
    redis_url: str = "",
    *,
    clock: Callable[[], float] | None = None,
    policy: QuotaPolicy | None = None,
) -> RateLimiter:
    """Return the limiter this configuration asks for.

    Empty ``redis_url`` — the default everywhere, including the public deployment — means the
    in-memory limiter and no import of the optional dependency. When ``policy`` is set, its
    default and per-key limits replace ``spec`` for the memory backend (Redis still uses the
    policy default expressed as a rate string).
    """

    if not redis_url.strip():
        if policy is not None:
            return (
                InMemoryLimiter.from_policy(policy)
                if clock is None
                else InMemoryLimiter.from_policy(policy, clock=clock)
            )
        return (
            InMemoryLimiter.from_spec(spec)
            if clock is None
            else InMemoryLimiter.from_spec(spec, clock=clock)
        )

    from gateway.redis_limiter import RedisLimiter

    redis_spec = policy.as_rate_spec() if policy is not None else spec
    return RedisLimiter.from_url(redis_url.strip(), redis_spec)


async def enforce_rate_limit(request: Request, api_key: str = Depends(require_api_key)) -> str:
    """Authenticate and consume one request from the key's rate-limit window."""

    limiter: RateLimiter = request.app.state.rate_limiter
    decision = await limiter.consume(api_key)
    if not decision.allowed:
        raise rate_limited(decision.retry_after)
    return api_key
