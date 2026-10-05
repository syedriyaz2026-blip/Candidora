# CI/CD Quality Gates

The existing `.github/workflows/ci.yml` runs locked dependency installation, Ruff lint and format, backend tests, migration upgrade/drift/downgrade, frontend typecheck/tests/build, dependency audits, seeded browser E2E, and backend/frontend Docker builds. It uses disposable MySQL and Redis service containers and CI-only credentials.

## Gate policy

Mandatory gates fail the workflow on genuine failures. The workflow must not deploy merely because verification passes. The production handoff is manual and requires the separate deployment gates and approvals documented in the release reports.

## Current CI limitations

The workflow is source-verified but has not run in hosted CI from this environment. Its strict Ruff format step currently fails against 16 existing files. Browser, Docker, MySQL, Redis, and dependency-audit steps require the hosted runner and service containers. No credentials are printed by the repository configuration.

## Release rule

Release verification requires backend and frontend tests, typecheck/build, authorization and tenant tests, migration validation, dependency checks, applicable E2E, artifact builds, required environment review, and explicit acceptance of any unavailable gate by the release owner.
