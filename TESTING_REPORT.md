# Testing report

## Current evidence

- Frontend Vitest suite: 30 tests passed in the existing workspace baseline.
- Frontend typecheck and production build: passed; SEO postbuild validation passed for 15 public routes.
- Alembic current/head: single `ci12345678901` head after the relationship migration.
- Focused relationship regression: `tests/test_relationships.py` passed and covers create, duplicate protection, filtered read, revoke, historical retention and recreate.
- Focused agency boundary regression: `test_agency_submission_requires_candidate_consent_and_preserves_company_ownership` passed with four relationship edges verified.

## Required release gates

Run backend pytest with the system Python environment, Alembic upgrade/downgrade/re-upgrade on SQLite and MySQL, cross-tenant and cross-agency authorization tests, concurrency tests for dedupe/submission limits, and the existing E2E suites.

No production certification is implied by local tests.
