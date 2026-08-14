"""In-process counters for the operations endpoint.

Deliberately dependency-free and in-memory: the gateway runs as a single free-tier process,
so a counter registry that survives a restart would need infrastructure this repository does
not pay for. Numbers reset when the process does, and ``/metrics`` says so.

The counters are named after decisions the edge made, not after status codes. ``auth_denied``
and ``rate_limited`` happen to be 401 and 429 today, but a client reading ``upstream_ok`` versus
``upstream_unconfigured`` learns something the status class cannot tell it: a 503 from an empty
URL is the free path behaving correctly, while a 502 from a configured one is an incident.
"""

import time
from dataclasses import dataclass, field
from threading import Lock
from typing import Literal

from pydantic import BaseModel, Field

UpstreamOutcome = Literal["ok", "down", "unconfigured"]


class LimiterInfo(BaseModel):
    """How the running limiter is configured and how far its window reaches."""

    backend: str = Field(description="'memory' or 'redis'.")
    limit: int = Field(description="Requests allowed per window, per identity.")
    window_seconds: float = Field(description="Length of one window in seconds.")
    scope: str = Field(
        description=(
            "'process' means the window is only shared by requests landing on the same "
            "instance. 'deployment' means every instance consults the same store."
        )
    )


class MetricsSnapshot(BaseModel):
    """The counters ``/metrics`` publishes for one gateway process."""

    version: str
    service: str
    uptime_seconds: float = Field(description="Seconds since this process started serving.")
    http_requests_total: int = Field(description="Responses produced by this process.")
    http_requests_by_status_class: dict[str, int] = Field(
        description="Response counts keyed by status class, such as '2xx'."
    )
    auth_denied_total: int = Field(description="Requests refused for a missing or unknown key.")
    rate_limited_total: int = Field(description="Requests refused for exhausting their window.")
    upstream_unconfigured_total: int = Field(
        description="Proxy calls answered without a call because the upstream URL is empty."
    )
    upstream_ok_total: int = Field(description="Proxy calls an upstream actually answered.")
    upstream_down_total: int = Field(
        description="Proxy calls where a configured upstream could not be reached."
    )
    rate_limiter: LimiterInfo
    tracing: str = Field(
        description="Active tracer: 'none' by default, 'otel-console' when GATEWAY_OTEL is set."
    )


@dataclass
class MetricsRegistry:
    """Thread-safe counters for one gateway process."""

    started_at: float = field(default_factory=time.monotonic)
    _lock: Lock = field(default_factory=Lock, repr=False)
    _requests_total: int = 0
    _by_status_class: dict[str, int] = field(default_factory=dict)
    _auth_denied_total: int = 0
    _rate_limited_total: int = 0
    _upstream_unconfigured_total: int = 0
    _upstream_ok_total: int = 0
    _upstream_down_total: int = 0

    def record(self, status_code: int, *, upstream_outcome: UpstreamOutcome | None = None) -> None:
        """Count one completed response and, when it was proxied, how that went."""

        status_class = f"{status_code // 100}xx"
        with self._lock:
            self._requests_total += 1
            self._by_status_class[status_class] = self._by_status_class.get(status_class, 0) + 1
            if status_code == 401:
                self._auth_denied_total += 1
            elif status_code == 429:
                self._rate_limited_total += 1
            if upstream_outcome == "unconfigured":
                self._upstream_unconfigured_total += 1
            elif upstream_outcome == "ok":
                self._upstream_ok_total += 1
            elif upstream_outcome == "down":
                self._upstream_down_total += 1

    def snapshot(self) -> dict[str, object]:
        """Return a consistent view of every counter."""

        with self._lock:
            return {
                "uptime_seconds": round(time.monotonic() - self.started_at, 3),
                "http_requests_total": self._requests_total,
                "http_requests_by_status_class": dict(sorted(self._by_status_class.items())),
                "auth_denied_total": self._auth_denied_total,
                "rate_limited_total": self._rate_limited_total,
                "upstream_unconfigured_total": self._upstream_unconfigured_total,
                "upstream_ok_total": self._upstream_ok_total,
                "upstream_down_total": self._upstream_down_total,
            }
