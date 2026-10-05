# Implementation Sprint 146 Report

**Selected issue:** SEC-001 — Complete direct API role/tenant matrix  
**Priority:** P0  
**Final status:** `IMPLEMENTED BUT NOT FULLY VERIFIED`

## Selection and initial evidence

The release reports and `Consolidated-Product-Backlog.md` identify object-level authorization and full role/tenant coverage as a P0 gap. Existing `backend/security.py` uses `owned`, candidate/agency/admin dependencies, and deterministic agency membership. Existing tests covered role boundaries, agency workflows, and foreign jobs/applications, but did not directly assert that a second candidate cannot download, modify, delete, or list another candidate's private resume.

## Root cause and approach

The confirmed issue was regression coverage depth rather than a demonstrated authorization bypass. The smallest safe fix was a focused API regression test using two synthetic users and an isolated test database. The test asserts that a foreign user receives 404 for private resume download, patch, and delete, and cannot see the record in their resume list.

## Files changed

- `tests/test_api.py` — added `test_private_resume_boundaries_reject_cross_tenant_api_access`.
- `docs/roadmap/Consolidated-Product-Backlog.md` — recorded the added evidence and remaining scope.
- `docs/roadmap/Remaining-Work-Matrix.md` — updated only the authorization row.

## Verification

Executed:

```text
.venv\Scripts\pytest.exe tests\test_api.py -q
.venv\Scripts\ruff.exe check backend\security.py tests\test_api.py
```

The focused API suite passed after the change, with the existing Starlette/httpx deprecation warning. Ruff passed. The full role matrix, agency membership-removal cases, every protected resource type, MySQL concurrency, hosted CI, and browser E2E remain unverified.

## Safety and compatibility

No production or application database was reset, dropped, truncated, reseeded, or modified. The test uses synthetic data and the existing isolated fixture database. No API behavior or permission rule was changed. Existing ownership and tenant checks remain authoritative.

## Rollback

Remove the single added test if required; no migration or runtime rollback is needed. Documentation should then be restored to the prior evidence statement.

## Recommended next issue

Implement **DATA-001 — concurrent lifecycle/idempotency safety** in an isolated MySQL environment. Prerequisites are a disposable `_test` database and concurrency test harness. Acceptance requires one valid application/decision/interview outcome, no duplicate events or notifications, safe retry behavior, and migration/database safety evidence.
