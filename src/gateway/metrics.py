"""In-process counters for the operations endpoint.

Deliberately dependency-free and in-memory: the gateway runs as a single free-tier process,
so a counter registry that survives a restart would need infrastructure this repository does
not pay for. Numbers reset when the process does, and ``/metrics`` says so.
"""

import time
from dataclasses import dataclass, field
from threading import Lock

from pydantic import BaseModel, Field


class MetricsSnapshot(BaseModel):
    """The counters ``/metrics`` publishes for one gateway process."""

    version: str
    service: str
    uptime_seconds: float = Field(description="Seconds since this process started serving.")
    http_requests_total: int = Field(description="Responses produced by this process.")
    http_requests_by_status_class: dict[str, int] = Field(
        description="Response counts keyed by status class, such as '2xx'."
    )
    unauthorized_total: int = Field(description="Responses that were refused with 401.")
    rate_limited_total: int = Field(description="Responses that were refused with 429.")


@dataclass
class MetricsRegistry:
    """Thread-safe counters for one gateway process."""

    started_at: float = field(default_factory=time.monotonic)
    _lock: Lock = field(default_factory=Lock, repr=False)
    _requests_total: int = 0
    _by_status_class: dict[str, int] = field(default_factory=dict)
    _unauthorized_total: int = 0
    _rate_limited_total: int = 0

    def record(self, status_code: int) -> None:
        """Count one completed response."""

        status_class = f"{status_code // 100}xx"
        with self._lock:
            self._requests_total += 1
            self._by_status_class[status_class] = self._by_status_class.get(status_class, 0) + 1
            if status_code == 401:
                self._unauthorized_total += 1
            elif status_code == 429:
                self._rate_limited_total += 1

    def snapshot(self) -> dict[str, object]:
        """Return a consistent view of every counter."""

        with self._lock:
            return {
                "uptime_seconds": round(time.monotonic() - self.started_at, 3),
                "http_requests_total": self._requests_total,
                "http_requests_by_status_class": dict(sorted(self._by_status_class.items())),
                "unauthorized_total": self._unauthorized_total,
                "rate_limited_total": self._rate_limited_total,
            }
