# Authorization Governance Implementation Report

**Finding:** ambiguous multi-agency context selection in `backend/api/agency.py::current_agency`.  
**Severity:** P1/P0 release evidence gap; no exploit was reproduced, but inconsistent context selection could scope agency operations unpredictably when timestamps tie.

## Change

Changed `current_agency` membership ordering from `created_at` only to `created_at, id`, aligning it with `backend/security.py::agency_membership`. Added a direct regression assertion in `tests/test_marketplace.py`.

## Verification

`pytest tests\test_marketplace.py -q` passed; Ruff passed. Existing authorization behavior, agency isolation, and public job visibility were preserved. No database migration was required.

## Remaining risks

Complete manager/recruiter/resource matrix, membership revocation, foreign interview/report/task/export access, MySQL concurrency, browser UI permission consistency, and distinct admin-role requirements remain open.
