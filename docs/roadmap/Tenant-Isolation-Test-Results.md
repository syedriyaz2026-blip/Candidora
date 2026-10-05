# Tenant Isolation Test Results

Sequential direct API tests passed for candidate private resume download/update/delete/list isolation, foreign jobs/applications, candidate denial of agency/admin routes, agency verification gates, agency workflow access, and deterministic multi-agency context. Evidence: `tests/test_api.py`, `tests/test_marketplace.py`, and `tests/test_extended_api.py`.

The current-agency tie-break regression now covers both `backend.security.agency_membership` and `backend.api.agency.current_agency`. Cross-agency reads/writes for every interview/report/attachment/export/task identifier and access after membership removal remain unverified.
