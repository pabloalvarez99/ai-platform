# Changelog

All notable changes to this project are documented in this file. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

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
