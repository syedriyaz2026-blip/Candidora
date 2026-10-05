# Prompt 100–160 Initial Baseline

Executed 2026-10-04 from `D:\JOB_AGENT` without touching application data:

| Command | Result |
|---|---|
| `.venv\Scripts\pytest.exe -q` | PASS; full backend suite completed, existing Starlette/httpx deprecation warning |
| `npm test -- --run` from `frontend` | PASS; 1 file, 7 tests |
| `npm run typecheck` | PASS |
| `npm run build` | PASS; Vite production build |
| `.venv\Scripts\ruff.exe check backend workers scheduler tests scripts` | PASS |
| `.venv\Scripts\alembic.exe heads` | PASS; one head `i12345678901` |

Known unverified areas: hosted CI, browser E2E in this run, live SMTP/OAuth/job providers, Redis/Celery runtime, MySQL concurrency, backup/restore, production ingress, monitoring, and deployment rollback. The directory is not a Git checkout; `git status` cannot provide a worktree diff.
