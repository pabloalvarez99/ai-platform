"""Dependency-free fixed-window rate limiting for the local gateway."""

import math
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from threading import Lock
from typing import Final

from fastapi import Depends, Request

from gateway.auth import require_api_key
from gateway.errors import GatewayError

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


@dataclass(frozen=True)
class RateLimitDecision:
    """Result of consuming one request from a fixed window."""

    allowed: bool
    retry_after: int


@dataclass
class _Window:
    started_at: float
    count: int


class FixedWindowRateLimiter:
    """Bound requests per API key without external infrastructure."""

    def __init__(
        self,
        limit: int,
        window_seconds: float,
        *,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.limit = limit
        self.window_seconds = window_seconds
        self._clock = clock
        self._windows: dict[str, _Window] = {}
        self._lock = Lock()

    @classmethod
    def from_spec(
        cls, spec: str, *, clock: Callable[[], float] = time.monotonic
    ) -> "FixedWindowRateLimiter":
        """Build a limiter from values such as ``30/min`` or ``2/second``."""

        match = _RATE_PATTERN.fullmatch(spec)
        if match is None:
            raise ValueError("GATEWAY_RATE_LIMIT must look like '30/min'.")
        limit = int(match.group("limit"))
        window_seconds = _WINDOW_SECONDS[match.group("unit").lower()]
        return cls(limit, window_seconds, clock=clock)

    def consume(self, identity: str) -> RateLimitDecision:
        """Consume a slot for one identity and report when it can retry."""

        now = self._clock()
        with self._lock:
            window = self._windows.get(identity)
            if window is None or now - window.started_at >= self.window_seconds:
                self._windows[identity] = _Window(started_at=now, count=1)
                return RateLimitDecision(allowed=True, retry_after=0)
            if window.count < self.limit:
                window.count += 1
                return RateLimitDecision(allowed=True, retry_after=0)
            retry_after = max(1, math.ceil(self.window_seconds - (now - window.started_at)))
            return RateLimitDecision(allowed=False, retry_after=retry_after)


async def enforce_rate_limit(request: Request, api_key: str = Depends(require_api_key)) -> str:
    """Authenticate and consume one request from the key's rate-limit window."""

    limiter: FixedWindowRateLimiter = request.app.state.rate_limiter
    decision = limiter.consume(api_key)
    if not decision.allowed:
        raise GatewayError(
            status_code=429,
            error="The API key exceeded its configured request rate.",
            error_type="rate_limited",
            headers={"Retry-After": str(decision.retry_after)},
        )
    return api_key
