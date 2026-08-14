# ADR-0001: Treat `dev-local` as a public fixture

- Status: Accepted
- Date: 2026-08-14

## Context

The free path must demonstrate a protected API without requiring a real secret. Shipping an
opaque credential in code, tests, documentation, or CI would make the portfolio unsafe and the
demo non-reproducible.

## Decision

Use the literal `dev-local` as the documented local fixture and default allowlist entry. It is
public, has no security value, and must never be reused in a shared or internet-facing deployment.
Real deployments replace `GATEWAY_API_KEYS` through their secret store. `.env.example` contains
empty values only.

## Consequences

- Clone-to-demo works without credential provisioning.
- Tests can prove 401 and success paths deterministically.
- Anyone can access a deployment left on the fixture, so deployment documentation treats key
  replacement as mandatory rather than implying the default is secure.
