# Changelog

All notable changes to this project are documented in this file. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- `RateLimiter` protocol with two implementations. `InMemoryLimiter` is the default and what the
  public host runs; `RedisLimiter` (optional extra `.[redis]`, enabled by `GATEWAY_REDIS_URL`)
  shares one fixed window across instances through a single `INCR` + conditional `PEXPIRE` Lua
  script. Identities are hashed before they become Redis keys, and an unreachable store fails open
  and counts it. CI installs no Redis; the decision logic is covered by a stub client and only the
  real-server test is skipped, unless `REDIS_URL` is set. Reasoning in
  [ADR-0002](docs/adr/0002-rate-limiter-backend.md).
- `GATEWAY_REDIS_URL` setting and the `redis` optional dependency group.
- `/metrics` publishes `rate_limiter`: backend, limit, window, and `scope` — `process` when the
  window reaches one instance, `deployment` when a shared store backs it — so the reach of the
  limit is data rather than a claim in the docs.
- `/metrics` counters named after the decision the edge made rather than the status code:
  `upstream_unconfigured_total`, `upstream_ok_total`, and `upstream_down_total`, so a 503 from an
  empty URL is distinguishable from a 502 against a configured one.
- In-process request journal and `GET /v1/platform/journal` (key required). Each entry records
  `request_id`, `method`, `path`, `status`, `key_id`, `upstream`, `latency_ms`, and `ts_offset`.
  `key_id` is a digest of the supplied key salted per process, so the raw key is never stored and
  the identifier is not comparable across restarts or instances. The buffer holds
  `GATEWAY_JOURNAL_CAPACITY` entries (default 200) and the payload reports `recorded_total` and
  `dropped_total`; `?limit=N` narrows the window and `?download=true` returns a file attachment.
- `GATEWAY_JOURNAL_CAPACITY` setting.
- Complete OpenAPI: every public route — `/`, `/health`, `/metrics`, `/v1/platform/status`,
  `/v1/platform/journal`, and both proxy paths — now carries a summary, a description, and a
  response model, with documented examples for the typed 401, 404, 413, 415, 429, 502, and 503
  failures. 429 documents its `Retry-After` header.
- `ERROR_CATALOG` in `gateway.errors` as the single source for the status-code-to-`error_type`
  pairing, plus `tests/test_errors.py`, which drives real requests and asserts the published
  examples still match what the gateway serves.
- `tests/test_openapi.py` pinning route coverage, per-operation summaries, unique operation ids,
  and the documented failure examples.
- Series navigation badges (P1–P5) and `docs/CASESTUDY.md`.
- `scripts/capture_ui.py` and the regenerated free-path status console captures in
  `docs/assets/`.
- Opt-in live end-to-end suite (`tests/test_e2e_live.py`, marker `e2e`), skipped unless
  `RUN_PORTFOLIO_E2E=1` and the four upstream URLs are set, with `scripts/e2e_local.ps1` and
  `scripts/e2e_local.sh` documenting the human-run setup. Default pytest and CI are unchanged:
  gateway-only, mocked, no upstream required.
- Open `GET /metrics` reporting process uptime, total HTTP requests, requests per status class,
  and separate unauthorized (401) and rate-limited (429) counters, in memory and per process.
- `fly.toml` for an alternate Docker host (still undeployed; Fly billing blocks `apps create`).
- Vercel production host **LIVE**: <https://pax-ai-gateway.vercel.app> (`main.py` +
  `@vercel/python`, empty upstreams, fixture key `dev-local`).

### Changed

- `[docs]` pins `playwright==1.62.0` exactly, and the capture script and README now state that
  byte-stability of the committed PNGs holds only for that pin and its Chromium build.
- The opt-in E2E port probe keeps its loopback socket bound until the 502 assertion finishes, so
  another process cannot claim the port mid-test, and the per-prefix routing assertion now also
  rejects 413, 415, and 429 as "the gateway answered, the upstream never saw it".
- **Breaking (metrics payload):** `/metrics` renames `unauthorized_total` to `auth_denied_total`.
  The counters are now named after the decision, not the status code, so they stay meaningful if
  a code ever changes.
- `FixedWindowRateLimiter` is now `InMemoryLimiter` behind the `RateLimiter` protocol, and
  `consume` is asynchronous. The synchronous core stays available as `consume_now`. `consume` is
  async even though the memory backend never awaits: widening the protocol after call sites exist
  would mean editing all of them.
- The proxy registers one route per HTTP method instead of one route answering six. FastAPI
  derives an operation id per route, so the previous shape published the same `operationId` for
  all six methods and any generated client collided on it. Operation ids are now spelled out
  (`proxy_service_get`, `proxy_path_post`, …) rather than inferred from set iteration order.
- README and `docs/SHIP.md` describe the limiter as an in-memory **fixed-window** counter scoped
  to one Vercel **function instance** — not a token bucket, and not per-isolate. Under Fluid
  Compute concurrent invocations can share an instance and therefore share its window. The same
  scope now explicitly covers `/metrics` and the journal.
- `docs/SHIP.md` adds the missing production-branch step: `vercel git connect` links the
  repository but does not set the production branch, which is configured under Project Settings →
  Environments → Production → Branch Tracking and verified through `link.gitBranch`.

## [0.1.0] - 2026-08-14

### Added

- FastAPI gateway with open health and a credential-free local path.
- Four explicit prefix rewrites with typed unconfigured/down failures and request-ID propagation.
- API-key authentication and per-key in-memory fixed-window rate limiting.
- Protected aggregate status API and accessible read-only console.
- Body-size, JSON content-type, and sensitive metadata redaction guardrails.
- Gateway-only Dockerfile, optional-profile Compose topology, architecture, ADR, and SHIP runbook.
- Offline CI with Ruff, strict mypy, and pytest; no upstream or provider credential required.

[Unreleased]: https://github.com/pabloalvarez99/ai-platform/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/pabloalvarez99/ai-platform/releases/tag/v0.1.0
