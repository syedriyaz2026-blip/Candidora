# Prompt 100–160 Test Strategy

Testing followed increasing risk: static lint and migration-head inspection, backend unit/API suites, frontend tests/typecheck/build, then focused security/workflow suites. Tests use synthetic fixtures and isolated SQLite setup; historical guarded MySQL evidence is recorded separately and was not rerun against the active application database.

Not run against live systems: production database operations, provider calls, real email, restricted job boards, backup restore, hosted CI, production ingress, Redis/Celery runtime, and uncontrolled load. Browser E2E and MySQL concurrency remain separate verification gates.
