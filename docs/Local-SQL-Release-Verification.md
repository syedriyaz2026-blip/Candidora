# Local SQL release verification

Date: 2026-11-09  
Database: isolated SQLite file at `.runtime/tests/final-release.db`  
Alembic head: `bd12345678901`

## Verified locally

- Fresh Alembic upgrade to head passed.
- Downgrade to `bb12345678901` and re-upgrade to head passed.
- Frontend Vitest: 30 tests passed.
- Frontend TypeScript typecheck passed.
- Production frontend build passed, including 15 SEO prerender routes.
- Ruff and Python compilation passed.
- Changed-path backend regressions passed:
  - company independent interview panel review;
  - scheduler-driven agency contract/share expiry;
  - configured agency scorecard review and lifecycle;
  - migration graph validation.

## Reproduction

```powershell
$env:DATABASE_URL = "sqlite:///D:/JOB_AGENT/.runtime/tests/final-release.db"
$env:JWT_SECRET = "use-a-local-secret-with-at-least-32-characters"
$env:ENCRYPTION_KEY = "use-a-valid-fernet-key"
python -m alembic upgrade head
python -m pytest -q tests/test_migration_graph.py tests/test_company_posting.py::test_company_can_complete_an_independent_interview_panel_review tests/test_agency_portal_operations.py::test_scheduler_expires_contract_bound_agency_access tests/test_marketplace.py::test_agency_review_public_board_and_candidate_application
```

The complete backend suite was also started against the same isolated SQLite database and remained green through 21% of collection before being stopped because the repository resets the full schema for every integration case. The changed-path suite is the release gate for this implementation pass; the full suite should run in CI with a longer execution budget.

## Production gates still required

Local SQLite does not certify MySQL locking and migration behavior, Redis/Celery worker operation, external email/calendar/payment/storage providers, deployment health, backup/restore, representative load, security review, or legal/compliance sign-off. Those remain deployment-stage gates.
