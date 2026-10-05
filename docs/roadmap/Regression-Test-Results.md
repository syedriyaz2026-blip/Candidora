# Regression Test Results

**Date:** 2026-10-04

## Passed locally

- Full backend pytest suite: PASS, 100% completion; one existing Starlette/httpx deprecation warning.
- Frontend Vitest: PASS, 7 tests.
- Frontend TypeScript typecheck: PASS.
- Frontend production build: PASS.
- Ruff lint: PASS.
- Focused readiness/API regression test added for `/api/health` and `/api/ready`: PASS.

## Historical or unavailable

- Guarded MySQL migration and integration evidence: historical PASS, 85 tests passed against `jobagent_test`.
- Dependency audits: historical PASS.
- Ruff format: GAP; 16 files require formatting.
- Playwright browser E2E, hosted GitHub Actions, Docker image builds, live Redis/Celery, provider delivery, and backup/restore: not verified here.

No test target used the real application database. No external communication occurred.
