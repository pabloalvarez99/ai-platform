# AI Platform Gateway

> Production-shaped AI systems: free-path demos, real architecture, measurable behavior,
> honest scope.

The operations layer of a five-project AI engineering series. It exposes one health endpoint
today; authentication, bounded proxying, rate limits, aggregated status, and guardrails are the
next local milestones.

Series: [AI Engineering Portfolio](https://github.com/pabloalvarez99?tab=repositories)

## Try free

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[dev]"
.\.venv\Scripts\python -m uvicorn gateway.main:app --port 8080
```

Open `http://127.0.0.1:8080/health`. No upstreams, provider keys, or paid APIs are required.

## Delivery status

| Milestone | Status | Evidence |
|---|---|---|
| M0 · gateway health + CI | LIVE | `/health` and offline tests |
| M1 · prefix proxy | PLANNED | — |
| M2 · API-key auth | PLANNED | — |
| M3 · in-memory rate limit | PLANNED | — |
| M4 · status API + console | PLANNED | — |
| M5 · body/redaction guardrails | PLANNED | — |

The documented `X-API-Key: dev-local` value is a local test fixture, not a credential.

## License

[MIT](LICENSE)
