# Testing report

## Current evidence

- Frontend Vitest suite: 30 tests passed in the existing workspace baseline.
- Migration check: passed before the relationship migration was added; rerun required after this change.
- Focused relationship regression: `tests/test_relationships.py` covers create, duplicate protection, filtered read, revoke, historical retention and recreate.

## Required release gates

Run backend pytest with the system Python environment, Alembic upgrade/downgrade/re-upgrade on SQLite and MySQL, cross-tenant and cross-agency authorization tests, concurrency tests for dedupe/submission limits, and the existing E2E suites.

No production certification is implied by local tests.
