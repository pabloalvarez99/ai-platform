"""Bounded in-process request journal.

The journal answers the first question an operator asks about an edge — "what did it
just serve?" — without adding infrastructure. It keeps the last N requests in a ring
buffer in the memory of one process: no database, no log shipper, no retention policy
to argue about. Entries disappear when the buffer wraps or the process restarts, and
``/v1/platform/journal`` reports both facts so nobody reads it as an audit log.

It never stores an API key. The key column is ``key_id``: a truncated digest of the
supplied key salted with a per-process random value. That makes it a correlation
handle — you can tell two requests apart, or group a burst by caller, within one
process lifetime — and nothing more. The salt is never exposed, so the identifier
cannot be matched against a key offline, and it deliberately does not survive a
restart.
"""

import hashlib
import json
import secrets
import time
from collections import deque
from collections.abc import Callable
from dataclasses import asdict, dataclass
from threading import Lock
from typing import Final

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field

from gateway import __version__
from gateway.errors import error_responses
from gateway.ratelimit import enforce_rate_limit

ANONYMOUS_KEY_ID: Final[str] = "anonymous"
KEY_ID_PREFIX: Final[str] = "k_"
KEY_ID_DIGITS: Final[int] = 12
AUDIT_EXPORT_SCHEMA_VERSION: Final[int] = 1
JSONL_MEDIA_TYPE: Final[str] = "application/x-ndjson"


@dataclass(frozen=True)
class JournalEntry:
    """One served request, recorded after the response was produced."""

    request_id: str
    method: str
    path: str
    status: int
    key_id: str
    upstream: str | None
    latency_ms: float
    ts_offset: float

    def as_dict(self) -> dict[str, object]:
        """Return the entry as plain JSON-ready data."""

        return asdict(self)


class RequestJournal:
    """Thread-safe ring buffer of recent requests for one gateway process."""

    def __init__(
        self,
        capacity: int = 200,
        *,
        clock: Callable[[], float] = time.monotonic,
        salt: str | None = None,
    ) -> None:
        self.capacity = capacity
        self._clock = clock
        self._started_at = clock()
        # Random per process: the key identifier is a correlation handle, not a
        # reversible or comparable fingerprint of the key itself.
        self._salt = salt if salt is not None else secrets.token_hex(16)
        self._entries: deque[JournalEntry] = deque(maxlen=capacity)
        self._recorded_total = 0
        self._lock = Lock()

    def key_id(self, api_key: str | None) -> str:
        """Return a stable, non-reversible identifier for one caller."""

        if not api_key:
            return ANONYMOUS_KEY_ID
        digest = hashlib.sha256(f"{self._salt}:{api_key}".encode()).hexdigest()
        return f"{KEY_ID_PREFIX}{digest[:KEY_ID_DIGITS]}"

    def record(
        self,
        *,
        request_id: str,
        method: str,
        path: str,
        status: int,
        api_key: str | None,
        upstream: str | None,
        latency_ms: float,
    ) -> JournalEntry:
        """Append one served request and return the entry that was stored."""

        entry = JournalEntry(
            request_id=request_id,
            method=method,
            path=path,
            status=status,
            key_id=self.key_id(api_key),
            upstream=upstream,
            latency_ms=round(latency_ms, 3),
            ts_offset=round(self._clock() - self._started_at, 3),
        )
        with self._lock:
            self._entries.append(entry)
            self._recorded_total += 1
        return entry

    def entries(self, limit: int | None = None) -> list[JournalEntry]:
        """Return recent entries newest first, optionally capped at ``limit``."""

        entries, _, _ = self.snapshot(limit)
        return entries

    def stats(self) -> tuple[int, int]:
        """Return ``(recorded_total, dropped_total)`` for this process."""

        _, recorded_total, dropped_total = self.snapshot()
        return recorded_total, dropped_total

    def snapshot(self, limit: int | None = None) -> tuple[list[JournalEntry], int, int]:
        """Return ``(entries, recorded_total, dropped_total)`` under one lock.

        Reading totals and entries separately can describe different buffer states when
        another request records between the two calls. Operators read this page as one
        consistent window, so the snapshot is atomic.
        """

        with self._lock:
            ordered = list(reversed(self._entries))
            recorded = self._recorded_total
            retained = len(self._entries)
        entries = ordered if limit is None else ordered[:limit]
        return entries, recorded, recorded - retained


class JournalEntryModel(BaseModel):
    """One recorded request as returned by the API."""

    request_id: str = Field(description="Correlation id, echoed as X-Request-ID.")
    method: str = Field(description="HTTP method of the recorded request.")
    path: str = Field(description="Request path, without the query string.")
    status: int = Field(description="Status code the gateway returned.")
    key_id: str = Field(
        description=(
            "Per-process salted digest of the supplied API key, or 'anonymous'. "
            "Never the key itself, and not comparable across restarts."
        )
    )
    upstream: str | None = Field(
        default=None,
        description="Portfolio prefix this request targeted, or null for gateway-local routes.",
    )
    latency_ms: float = Field(description="Milliseconds the gateway spent on the request.")
    ts_offset: float = Field(description="Seconds since this process started serving.")


class JournalPage(BaseModel):
    """A bounded window over one process's recent requests."""

    version: str
    capacity: int = Field(description="Ring-buffer size, from GATEWAY_JOURNAL_CAPACITY.")
    recorded_total: int = Field(description="Requests recorded since this process started.")
    dropped_total: int = Field(
        description="Requests already evicted by the ring buffer. Non-zero is normal."
    )
    returned: int = Field(description="Number of entries in this response.")
    entries: list[JournalEntryModel] = Field(description="Recent requests, newest first.")


JOURNAL_DESCRIPTION: Final[str] = """
Return the last requests this gateway process served, newest first.

Scope is deliberate and stated in the payload: one process, one ring buffer, `capacity`
entries. `dropped_total` counts what the buffer already evicted, and both numbers reset when
the process does. On Vercel each function instance keeps its own journal, so this is a
sample of traffic, not a fleet-wide audit log — use it to answer "what did this instance just
do", never "did request X ever happen".

`key_id` is a per-process salted digest of the supplied key. The raw key is never stored,
logged, or returned. Add `?download=true` to get the same JSON as a file attachment.

Audit export: `?format=jsonl` returns newline-delimited JSON (NDJSON). The first line is a
`type=meta` header (`schema_version`, capacity, recorded/dropped totals); each following line
is one entry with hashed `key_id` only. The published fixture string `dev-local` never appears
in the export body.
"""


def render_audit_jsonl(
    journal: RequestJournal,
    entries: list[JournalEntry],
    *,
    recorded_total: int,
    dropped_total: int,
) -> str:
    """Serialize a journal snapshot as audit JSONL (meta line + entry lines)."""

    meta = {
        "type": "meta",
        "schema_version": AUDIT_EXPORT_SCHEMA_VERSION,
        "version": __version__,
        "capacity": journal.capacity,
        "recorded_total": recorded_total,
        "dropped_total": dropped_total,
        "returned": len(entries),
    }
    lines = [json.dumps(meta, separators=(",", ":"), ensure_ascii=False)]
    for entry in entries:
        payload = {"type": "entry", **entry.as_dict()}
        lines.append(json.dumps(payload, separators=(",", ":"), ensure_ascii=False))
    return "\n".join(lines) + ("\n" if lines else "")


router = APIRouter(tags=["operations"])


@router.get(
    "/v1/platform/journal",
    response_model=JournalPage,
    summary="Recent requests served by this gateway process",
    description=JOURNAL_DESCRIPTION,
    responses={
        **error_responses(401, 429),
        200: {
            "description": (
                "JSON journal page (default) or NDJSON audit export when format=jsonl. "
                "Raw API keys never appear; only salted key_id digests."
            ),
            "content": {
                "application/json": {},
                JSONL_MEDIA_TYPE: {
                    "schema": {"type": "string"},
                    "example": (
                        '{"type":"meta","schema_version":1,"capacity":200,'
                        '"recorded_total":1,"dropped_total":0,"returned":1}\n'
                        '{"type":"entry","request_id":"…","method":"GET",'
                        '"path":"/health","status":200,"key_id":"anonymous",'
                        '"upstream":null,"latency_ms":0.5,"ts_offset":0.1}\n'
                    ),
                },
            },
        },
    },
    dependencies=[Depends(enforce_rate_limit)],
)
async def platform_journal(
    request: Request,
    limit: int = Query(default=50, ge=1, le=10_000, description="Maximum entries to return."),
    download: bool = Query(
        default=False, description="Return the payload as a file attachment."
    ),
    format: str = Query(
        default="json",
        pattern="^(json|jsonl)$",
        description="json (default page) or jsonl (audit export, hashed keys only).",
    ),
) -> Response:
    """Return a bounded, key-free view of recent traffic."""

    journal: RequestJournal = request.app.state.journal
    entries, recorded_total, dropped_total = journal.snapshot(limit)

    if format == "jsonl":
        body = render_audit_jsonl(
            journal,
            entries,
            recorded_total=recorded_total,
            dropped_total=dropped_total,
        )
        headers: dict[str, str] = {}
        if download:
            headers["Content-Disposition"] = 'attachment; filename="gateway-audit.jsonl"'
        return Response(content=body, media_type=JSONL_MEDIA_TYPE, headers=headers)

    page = JournalPage(
        version=__version__,
        capacity=journal.capacity,
        recorded_total=recorded_total,
        dropped_total=dropped_total,
        returned=len(entries),
        entries=[JournalEntryModel.model_validate(entry.as_dict()) for entry in entries],
    )
    json_headers: dict[str, str] | None = (
        {"Content-Disposition": 'attachment; filename="gateway-journal.json"'}
        if download
        else None
    )
    return JSONResponse(content=page.model_dump(mode="json"), headers=json_headers)
