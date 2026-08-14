# SHIP — AI Platform v0.1.0

## What CI proves

- The gateway starts and `/health` is open.
- Every `/v1/*` surface is protected by the documented API-key fixture.
- All four prefix rewrites work against mocked HTTP upstreams.
- Unconfigured and down upstreams return typed 503/502 responses without hanging.
- Request IDs reach upstream requests and client responses.
- Per-key limits return typed 429 responses with `Retry-After`.
- Aggregated status distinguishes `up`, `down`, and `unconfigured`.
- Body limits, JSON content types, and log redaction are enforced.
- Ruff, strict mypy, and pytest run with provider keys and upstream URLs empty.

CI does **not** prove that P1–P4 are deployed, that the optional compose profile works on every
host, that traffic is production-grade, or that combining services improves AI quality.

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
- [ ] M7 tag/release after exact-`main` CI is green
- [ ] Hosted multi-service deployment (PLANNED)
- [ ] Distributed rate limit (PLANNED)
- [ ] TLS termination and key rotation automation (deployment concerns; PLANNED)
- [ ] Console screenshot (polish; PLANNED)
