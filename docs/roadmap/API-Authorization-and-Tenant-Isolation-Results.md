# API Authorization and Tenant Isolation Results

Focused tests passed sequentially for authentication, CSRF, OAuth state/PKCE, candidate/admin/agency boundaries, private resume cross-tenant access, foreign jobs/applications, agency verification, and deterministic multi-agency membership.

Relevant controls are in `backend/security.py`: `current_user`, `candidate_user`, `agency_user`, `verified_agency_user`, `agency_membership`, `owned`, `admin_user`, and filtered `public`. Direct API tests are in `tests/test_api.py`, `tests/test_marketplace.py`, and `tests/test_extended_api.py`.

Remaining: complete manager/recruiter matrix, membership-removal effects, every interview/report/export path, and two-agency manipulation tests. Hidden frontend controls are not treated as authorization.
