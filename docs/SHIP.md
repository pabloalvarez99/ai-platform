# SHIP — AI Platform v0.1.0

## What CI proves

- The gateway starts and `/health` is open.
- `/metrics` is open and counts requests, status classes, 401s, and 429s per process.
- Every `/v1/*` surface is protected by the documented API-key fixture.
- All four prefix rewrites work against mocked HTTP upstreams.
- Unconfigured and down upstreams return typed 503/502 responses without hanging.
- Request IDs reach upstream requests and client responses.
- Per-key limits return typed 429 responses with `Retry-After`.
- Aggregated status distinguishes `up`, `down`, and `unconfigured`.
- Body limits, JSON content types, and log redaction are enforced.
- Ruff, strict mypy, and pytest run with provider keys and upstream URLs empty.

CI does **not** prove that P1–P4 are deployed, that the optional compose profile works on every
host, that traffic is production-grade, or that combining services improves AI quality. CI has
never built the four sibling images and never runs the `e2e` suite.

## Opt-in live end-to-end

`tests/test_e2e_live.py` is marked `e2e` and deselected by the default pytest configuration. It
runs only when a human sets `RUN_PORTFOLIO_E2E=1` **and** all four upstream URLs, against
services that human started. `scripts/e2e_local.ps1` and `scripts/e2e_local.sh` document those
commands, probe every `/health` first, and exit non-zero if anything is down.

When enabled it checks gateway liveness, a typed 401 without a key, a status snapshot in which
no service reports `unconfigured`, one small free-path POST per prefix, and a typed 502 against
a deliberately closed local port. The per-prefix assertion is about routing, not answer quality.

This is operator-run evidence. It is not a gate, not a CI job, and not a claim that this
repository deploys or operates P1–P4.

## Console capture

`python scripts/capture_ui.py` rebuilds `docs/assets/ui-status-unconfigured.png` from a gateway
it starts itself on an ephemeral loopback port with every upstream URL empty — the four
`unconfigured` badges are the real free path, not a mock. The optional second image points one
upstream at a local `/health` stub to show the `up` badge; no portfolio service runs. Both
captures pin the viewport and the request id and print a SHA-256 digest for rerun comparison.

Those digests are reproducible only against the pinned `playwright==1.62.0` and the Chromium
build it installs; `[docs]` pins the exact version for that reason. Re-running the script on
2026-08-14 with that pin reproduced the committed PNGs byte for byte:

```text
a4219dc369a0dace5978dcde7ad8f25c577ce494655534b738628c6a839b9480  docs/assets/ui-status-unconfigured.png
4c502d64661b98161b6a43baaa018c1b85e35c3c1e34d5c464a0cc5aa3365728  docs/assets/ui-status-partial.png
```

A digest change after a Playwright or Chromium upgrade is expected and means the PNGs need
recommitting, not that the console behaviour changed.

## Hosted free-path gateway — PLANNED (blocked on Fly billing)

`fly.toml` in the repository root is a complete, reviewed gateway-only deployment: Fly builds the
existing `Dockerfile`, serves port 8080 behind forced HTTPS, health-checks `GET /health`, and runs
one `shared-cpu-1x` 256 MB machine with `auto_stop_machines` and `min_machines_running = 0` so an
idle demo costs nothing. All four upstream URLs are the empty string in `[env]`, and
`GATEWAY_API_KEYS=dev-local` is plain config because that key is a public fixture.

It is not deployed. `fly apps create pax-ai-gateway --org personal` on 2026-08-14 returned:

```
Error: We need your payment information to continue! Add a credit card or buy credit:
https://fly.io/dashboard/<org>/billing
```

The image Fly would run was still verified locally on 2026-08-14: `docker build -t
pax-ai-gateway:local .` then `docker run -p 8098:8080 -e GATEWAY_API_KEYS=dev-local` served
`GET /health` 200, `GET /` 200 with four `unconfigured` services, `GET /metrics` 200, and
`GET /v1/platform/status` 200 with `dev-local` / 401 without it. Only the hosting step is missing.

Fly requires a card on file before an app can be created, even inside the free allowance. No URL
is published until that is resolved — a fabricated link would be worse than a missing one. Once
billing is attached, the whole deployment is:

```powershell
fly apps create pax-ai-gateway --org personal
fly deploy
Invoke-RestMethod https://pax-ai-gateway.fly.dev/health
Invoke-RestMethod https://pax-ai-gateway.fly.dev/metrics
Invoke-RestMethod https://pax-ai-gateway.fly.dev/v1/platform/status `
  -Headers @{"X-API-Key"="dev-local"}
```

The hosted app would run **P5 only**. It does not run, deploy, or proxy to P1–P4, so its console
shows four `unconfigured` services and every `/v1/{rag,research,tasks,code}` call returns the
typed 503. That is the honest free path, not a degraded state.

## Gateway-only runbook

```powershell
docker compose up --build
Invoke-RestMethod http://127.0.0.1:8080/health
Invoke-RestMethod http://127.0.0.1:8080/v1/platform/status `
  -Headers @{"X-API-Key"="dev-local"}
docker compose down
```

Default Compose starts only `gateway`. The optional services are behind the `portfolio` profile,
and their sibling build contexts are references—not vendored code or submodules.

## Optional sibling profile

Before using `docker compose --profile portfolio up --build`, verify each sibling Dockerfile and
set gateway URLs to the internal service names in an ignored `.env`, for example
`PRODUCTION_RAG_URL=http://rag:8000`. This path is DECLARED and operator-integrated, not a CI gate.

## Release checklist

- [x] M0 health and offline CI
- [x] M1 four-prefix proxy and typed upstream failures
- [x] M2 API-key authentication
- [x] M3 in-memory per-key rate limit
- [x] M4 protected status API and open console
- [x] M5 body and redaction guardrails
- [x] M6 architecture and compose runbook
- [x] M7 tag/release after exact-`main` CI is green
- [x] M8 status console capture regenerated by `scripts/capture_ui.py`
- [x] M9 opt-in live E2E, deselected by default, never a CI gate
- [x] M10 open `/metrics` process counters
- [ ] Hosted free-path gateway on Fly (PLANNED — `fly.toml` ready, blocked on Fly billing)
- [ ] Hosted multi-service deployment (PLANNED)
- [ ] Distributed rate limit (PLANNED)
- [ ] TLS termination and key rotation automation (deployment concerns; PLANNED)
