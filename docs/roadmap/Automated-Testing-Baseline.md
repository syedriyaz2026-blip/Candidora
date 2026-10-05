# Automated Testing Baseline

**Date:** 2026-10-04

The repository uses pytest for backend/API/workers, Vitest and Testing Library for frontend unit tests, Playwright for browser E2E, Alembic for migration checks, Ruff for Python quality, TypeScript/Vite for frontend validation, and GitHub Actions for CI.

## Executed evidence

| Check | Result |
|---|---|
| `.venv\Scripts\pytest.exe -q` | PASS; full suite reached 100%, with one existing Starlette/httpx deprecation warning |
| `npm test -- --run` | PASS; 7 tests |
| `npm run typecheck` | PASS |
| `npm run build` | PASS; 2,189 modules transformed |
| `ruff check backend workers scheduler tests scripts` | PASS |
| `ruff format --check backend workers scheduler tests scripts` | FAIL/GAP; 16 existing files require formatting |
| guarded MySQL migration/test scripts | Historical PASS; isolated `jobagent_test`, 85 tests passed |
| dependency audits | Historical PASS; no known vulnerabilities in audited scopes |

## Covered areas

Authentication/CSRF/session behavior, ownership and tenant isolation, resume upload/download/delete, job deduplication and validation, application lifecycle, interviews and review gates, notifications, worker retries/dead letters, scheduler leases, OAuth state protection, agency permissions, and marketplace workflows have direct tests.

## Missing or blocked areas

Browser E2E requires a running seeded API/frontend and browser binaries. Real Redis/Celery execution, provider delivery, backup/restore, production deployment, and hosted CI execution were not verified in this local environment. Coverage percentage was not measured because no coverage tool was run.
