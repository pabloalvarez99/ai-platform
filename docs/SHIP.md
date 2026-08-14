# SHIP — AI Platform v1.0.0

## What CI proves

- The gateway starts and `/health` is open.
- `/metrics` is open and counts requests, status classes, decision counters
  (`auth_denied`, `rate_limited`, `upstream_unconfigured`, `upstream_ok`, `upstream_down`),
  the active rate-limiter backend/scope, and the active tracer name — all per process.
- Every `/v1/*` surface is protected by the documented API-key fixture.
- All four prefix rewrites work against mocked HTTP upstreams.
- Unconfigured and down upstreams return typed 503/502 responses without hanging.
- Request IDs reach upstream requests and client responses.
- Per-key limits return typed 429 responses with `Retry-After` (memory limiter in CI; Redis
  tests skip unless `REDIS_URL` is set).
- Aggregated status distinguishes `up`, `down`, and `unconfigured` as first-class states.
- Body limits, JSON content types, and log redaction are enforced.
- The request journal is keyed, caps at `GATEWAY_JOURNAL_CAPACITY`, and never stores raw keys.
- Audit export (`format=jsonl`) never contains the fixture string `dev-local`.
- Quota policy file defaults to 30/min and matches characterization tests.
- Sibling v0.3 fixture contracts and proxy chaos (429/502/timeout) stay offline (`respx`).
- OpenAPI documents every public route with typed failure examples that match live responses.
- Ruff, strict mypy, and pytest run with provider keys and upstream URLs empty; OTel and Redis
  extras are not installed in CI.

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
build it installs; `[docs]` pins the exact version for that reason. The console gained a summary
line, a per-row explanation, and a state legend, so both captures were rebuilt on 2026-08-14
under that pin:

```text
1aae8a4af48c57b9ca5a18dbcfcdaf8393a9f1631e828ae9e460e0c2fd22d4d2  docs/assets/ui-status-unconfigured.png
3aafe01a9c81e7feab9694e16e77bf8ad1ff9b64d875f6dc0d54bfcfef24f50b  docs/assets/ui-status-partial.png
```

A digest change after a Playwright or Chromium upgrade is expected and means the PNGs need
recommitting, not that the console behaviour changed.

## Hosted free-path gateway — LIVE on Vercel

Public URL: <https://pax-ai-gateway.vercel.app>

Verified 2026-08-14 after production deploy:

| Request | Result |
|---|---|
| `GET /health` | 200 `{"status":"ok","service":"gateway"}` |
| `GET /` | 200 status console |
| `GET /metrics` | 200 per-process counters |
| `GET /v1/platform/status` without key | 401 `unauthorized` |
| `GET /v1/platform/status` + `X-API-Key: dev-local` | 200, `gateway=up`, four `unconfigured` |

This is the gateway alone on Vercel Functions (Python 3.12). Upstream URLs are empty.
`dev-local` is a public fixture. Rate limits are **per instance**, not a global store —
honest for serverless. It does **not** run P1–P4.

`fly.toml` remains in the repo as an alternate Docker path. Fly is still **PLANNED** (billing
blocks `apps create`); Vercel is the live host. The public project leaves the four `*_URL`
variables, `GATEWAY_REDIS_URL`, and `GATEWAY_OTEL` empty on purpose.

```powershell
Invoke-RestMethod https://pax-ai-gateway.vercel.app/health
Invoke-RestMethod https://pax-ai-gateway.vercel.app/metrics
Invoke-RestMethod https://pax-ai-gateway.vercel.app/v1/platform/status `
  -Headers @{"X-API-Key"="dev-local"}
```

### What serverless changes about the numbers

Read `/metrics`, the request journal, and the rate limiter as per-function-instance, not
per-deployment. Vercel runs the gateway as Python functions, and the limiter is a fixed-window
counter held in that function instance's process memory — not a token bucket, and not backed by
Redis or any shared store. Under Fluid Compute several concurrent invocations can share one
instance and therefore one set of counters, while a client spread across several warm instances
can legitimately exceed the advertised limit in aggregate. `/metrics` and `/v1/platform/journal`
have the same scope: one instance's slice of traffic, not a fleet total. Instances are recycled,
so all three reset without warning, and a request that lands on a cold one pays a cold start —
first-byte latency of a few hundred milliseconds up to a couple of seconds, on top of the usual
response time. This is the honest shape of the free path, not a defect: a shared limiter and
durable counters need a backing store the free tier does not include. Same caveat as everywhere
else on this page — the hosted deployment is **P5 only** and never runs P1–P4.

### Deploys come from git

The Vercel project is connected to `github.com/pabloalvarez99/ai-platform` with `main` as the
production branch, so a push to `main` builds and promotes on its own — no `vercel --prod` step.
Other branches get preview deployments at their own URLs; production only moves when `main` does.

The connection was made from the CLI:

```powershell
vercel link --yes --scope pablo-figueroas-projects-015bb2fb --project pax-ai-gateway
vercel git connect https://github.com/pabloalvarez99/ai-platform --yes
```

Pass the repository URL explicitly, as above. The bare `vercel git connect` infers the remote from
the local `.git` **directory** and fails inside a `git worktree`, where `.git` is a file pointing at
the parent checkout: `Error: No local Git repository found`. Confirm the link with
`GET /v9/projects/<projectId>` — `vercel project inspect` does not print it.

Connecting the repository does not by itself decide which branch is production. Set that in the
dashboard: **Project Settings → Environments → Production → Branch Tracking → `main`**, then save.
The CLI has no flag for it. Verify the setting rather than assuming it:

```powershell
# link.gitBranch is the production branch; look for "main"
vercel api "/v9/projects/pax-ai-gateway" | ConvertFrom-Json |
  Select-Object -ExpandProperty link | Select-Object type, org, repo, gitBranch
```

An end-to-end check is cheaper still: push a commit to `main`, then confirm the newest deployment
is `production` and not `preview`.

```powershell
vercel ls pax-ai-gateway --scope pablo-figueroas-projects-015bb2fb
curl -s https://pax-ai-gateway.vercel.app/health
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
- [x] Hosted free-path gateway on Vercel (LIVE — https://pax-ai-gateway.vercel.app)
- [ ] Hosted free-path gateway on Fly (PLANNED — `fly.toml` ready, blocked on Fly billing)
- [ ] Hosted multi-service deployment (PLANNED)
- [ ] Distributed rate limit (PLANNED)
- [ ] TLS termination and key rotation automation (deployment concerns; PLANNED)
