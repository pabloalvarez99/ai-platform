# ADR-0003: Upstream URLs stay empty until env says otherwise

- Status: Accepted
- Date: 2026-08-14
- Relates to [ADR-0001](0001-demo-key.md) and [ADR-0002](0002-rate-limiter-backend.md).

## Context

The gateway rewrites four prefixes onto four portfolio services. Each rewrite needs a base URL.
The public host deliberately runs **P5 only**: empty upstreams, four `unconfigured` badges, and
typed `503 upstream_unconfigured` on every proxy call. That free path is the product claim, not
a temporary gap.

Three failure modes had already bitten similar demos elsewhere:

1. A convenience URL committed to `.env.example` or `docker-compose.yml` so "the demo looks fuller."
2. A public Vercel/Fly project with sibling URLs set, so the console shows four green badges that
   no cloner can reproduce.
3. A schemeless host (`127.0.0.1:8000`) that passes configuration and only fails later as a 502.

## Decision

**Empty string means unconfigured. Absolute `http://` or `https://` means opt-in. Nothing else.**

- `PRODUCTION_RAG_URL`, `AGENTIC_RAG_URL`, `MAO_URL`, and `REPOMIND_URL` default to `""`.
- `.env.example` lists every variable with an empty value. Committed deployment files
  (`vercel.json`, `docker-compose.yml`, `fly.toml`, `Dockerfile`) must not hardcode a routable
  upstream host.
- The public Vercel project leaves all four empty. Prefer that over "set them for the screenshot."
- A non-empty value that does not start with `http://` or `https://` is rejected at settings load
  time, before any request is served.
- Status treats `unconfigured` as a first-class state (neutral badge, explanation of which env
  var opts in), never as a red error.

## Consequences

- The free path stays cloneable and honest: four empty URLs is what production runs and what CI
  asserts.
- Pointing a local gateway at a sibling is one PowerShell `$env:` line, not a fork of the repo.
- A typo in a URL fails fast at process start instead of per request.
- Tests (`tests/test_settings.py`) pin the "no hardcoded upstream" rule so a future convenience
  commit fails the build.
- Live E2E remains opt-in (`RUN_PORTFOLIO_E2E=1` + four URLs) and is never a CI gate.
