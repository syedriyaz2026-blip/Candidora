# Testing and Quality Gates

Local evidence on 2026-10-04: full pytest suite passed; Vitest passed 7 tests; TypeScript typecheck, Vite production build, and Ruff lint passed. Historical guarded MySQL migration/integration evidence passed 85 tests against `jobagent_test`. Dependency audits reported no known vulnerabilities in their audited scopes.

The GitHub workflow `.github/workflows/ci.yml` runs locked installs, Ruff, pytest, migration checks, frontend tests/build, audits, seeded Playwright E2E, and Docker builds with ephemeral MySQL/Redis. It has not been executed from this environment. Strict Ruff format currently reports 16 existing files. Browser E2E, hosted CI, live broker/provider, backup/restore, and production checks remain unverified. No coverage percentage is claimed.

Mandatory release checks and exceptions are documented in `docs/roadmap/CI-CD-Quality-Gates.md`.
