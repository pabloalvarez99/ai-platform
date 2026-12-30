# Changelog

All notable changes to this project are documented in this file. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Fixed

- The proxy no longer forwards paths with dot segments. `/v1/code/%2e%2e/%2e%2e/admin` used to
  reach `/admin` on the upstream; it now answers a typed 404 and nothing is sent.
- Escaped `?`, `#` and `%` in a proxied path stay in the path.
- An `X-API-Key` with non-ASCII characters answers a typed 401 instead of a 500.

## [1.0.0] - 2026-08-14

### Added

- Season ledger [docs/SEASON.md](docs/SEASON.md): 15 invariants, threat model, 90-day plan.
- Quota policy as data: [config/quota_policy.json](config/quota_policy.json) (default 30/min),
  loader, per-key overrides, characterization tests.
- Audit export: `GET /v1/platform/journal?format=jsonl` (NDJSON, hashed `key_id` only);
  tests forbid the fixture string `dev-local` in the export body; OpenAPI documents the media type.
- Hosted HTTP transcripts under `docs/assets/transcripts/` (status/journal 401 and 200).
- Sibling v0.3 offline fixtures: research compare, mao replay, repomind refs/history.
- Proxy chaos suite: sibling 429/502/timeout with preserved `request_id` and typed transport 502.
- [scripts/preview_upstreams_dry_run.ps1](scripts/preview_upstreams_dry_run.ps1) (never writes production).
- [docs/REDIS-MATRIX.md](docs/REDIS-MATRIX.md) memory vs Redis matrix.
- Load artifact [docs/assets/load.json](docs/assets/load.json) via
  [scripts/load_public_edge.py](scripts/load_public_edge.py) (health + 401 only, single-isolate label).
- [docs/RUNBOOK.md](docs/RUNBOOK.md): all-unconfigured, 401 storm, preview-pointed-at-prod.
- Expanded [docs/CASESTUDY.md](docs/CASESTUDY.md) (≥1500 words).

### Still PLANNED

- Fly deploy (billing blocks free path — do not claim live Fly).
- Global / deployment-wide 429 on the public Vercel host without Redis.
- Durable multi-instance SIEM audit log; OAuth; Prometheus scrape durability.

## [0.3.0] - 2026-08-14

### Added

- Edge hygiene headers on every response: `X-Content-Type-Options`, `X-Frame-Options`,
  `Referrer-Policy`, `Permissions-Policy`.
- Proxy contract tests against committed sibling HTTP fixtures (`tests/fixtures/siblings/`) via
  `respx` — P2 research done/refused, P3 tasks done, P4 code ask + symbols. CI never calls Vercel.
- Empty-URL coverage for every proxy prefix (`rag`, `research`, `tasks`, `code`) as typed
  `503 upstream_unconfigured`; transport failures remain typed `502`; sibling application 5xx
  bodies pass through with `X-Request-ID`.
- Redis client connect/command timeouts (0.5s) so a hung store fails open; port taken from URL.
- Journal `snapshot()` under one lock; explicit test that the published `dev-local` fixture key
  never appears raw in `/v1/platform/journal`.
- Upstream URL validation requires a hostname (rejects `http://`, `http://:8000`).
- [docs/PREVIEW-UPSTREAMS.md](docs/PREVIEW-UPSTREAMS.md) captain-only preview recipe; production
  env stays empty ([ADR-0004](docs/adr/0004-production-env-stays-empty.md)).

### Changed

- OpenAPI 429 description is backend-neutral and points at `/metrics` `rate_limiter.scope`.
- Proxy OpenAPI documents a `default` response for forwarded upstream statuses.
- Status console lede states this deployment does not host the four portfolio systems.

## [0.2.0] - 2026-08-14

### Added

- In-process request journal and `GET /v1/platform/journal` (key required). Each entry records
  `request_id`, `method`, `path`, `status`, `key_id`, `upstream`, `latency_ms`, and `ts_offset`.
  `key_id` is a process-salted digest so the raw key is never stored; the buffer holds
  `GATEWAY_JOURNAL_CAPACITY` entries (default 200); `?limit=N` and `?download=true` are
  supported.
- Complete OpenAPI for every public route, with documented examples for typed 401, 404, 413,
  415, 429, 502, and 503 failures. `ERROR_CATALOG` is the single source of truth; tests assert
  live responses still match the published examples.
- `RateLimiter` protocol with `InMemoryLimiter` (default / public host) and optional
  `RedisLimiter` (`.[redis]`, `GATEWAY_REDIS_URL`). CI uses memory; real Redis tests skip unless
  `REDIS_URL` is set. Reasoning in [ADR-0002](docs/adr/0002-rate-limiter-backend.md).
- `/metrics` decision counters: `auth_denied_total`, `rate_limited_total`,
  `upstream_unconfigured_total`, `upstream_ok_total`, `upstream_down_total`, plus
  `rate_limiter` (backend/limit/window/scope) and `tracing`.
- `Tracer` protocol, process-default `NullTracer`, and optional OTel console exporter behind
  `GATEWAY_OTEL=1` (`.[otel]`). Default off on CI and the public host.
- Upstream URL validation: empty = unconfigured; non-empty must be absolute `http://` or
  `https://`. Status console treats `unconfigured` as a first-class neutral state.
  [ADR-0003](docs/adr/0003-optional-upstreams.md).
- Case study sections on why the gateway is not the four systems, why fixture keys, and why Fly
  remains PLANNED.

### Changed

- **Breaking (metrics payload):** `unauthorized_total` → `auth_denied_total`; counters named
  after the decision, not only the status code.
- `FixedWindowRateLimiter` → `InMemoryLimiter` behind `RateLimiter`; `consume` is async.
- Proxy registers one route per HTTP method so OpenAPI operation ids stay unique.
- README/SHIP describe limiter, metrics, and journal as per Vercel function instance; no global
  429 claim on the public host. Fly stays PLANNED; Vercel is the live free-path host.
- Status console summary, per-row meaning, and state legend; captures rebuilt.

## [0.1.0] - 2026-08-14

### Added

- FastAPI gateway with open health and a credential-free local path.
- Four explicit prefix rewrites with typed unconfigured/down failures and request-ID propagation.
- API-key authentication and per-key in-memory fixed-window rate limiting.
- Protected aggregate status API and accessible read-only console.
- Body-size, JSON content-type, and sensitive metadata redaction guardrails.
- Gateway-only Dockerfile, optional-profile Compose topology, architecture, ADR, and SHIP runbook.
- Offline CI with Ruff, strict mypy, and pytest; no upstream or provider credential required.

[Unreleased]: https://github.com/pabloalvarez99/ai-platform/compare/v0.3.0...HEAD
[0.3.0]: https://github.com/pabloalvarez99/ai-platform/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/pabloalvarez99/ai-platform/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/pabloalvarez99/ai-platform/releases/tag/v0.1.0
