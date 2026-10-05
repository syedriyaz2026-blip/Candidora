# CI/CD Quality Gates Report

`.github/workflows/ci.yml` defines locked Python/Node installation, ephemeral MySQL/Redis, Ruff lint/format, pytest, Alembic migration checks, frontend typecheck/tests/build, dependency audits, seeded Playwright E2E, Docker builds, and artifact upload. A manual deployment handoff is gated on the verification job.

Local evidence: frontend tests/build/typecheck, Alembic head, Docker Compose config, backend tests, Ruff lint, and historical guarded MySQL/audit checks passed. Hosted workflow execution is unavailable here. Strict Ruff formatting still reports 16 existing files. Browser E2E, Docker image builds, live Redis/Celery, and deployment handoff remain unverified.

CI contains test-only credentials and ephemeral services; no production credentials belong in workflow output. A workflow definition is not execution evidence.
