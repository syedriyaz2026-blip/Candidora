# Cross-Role Authorization Test Results

| Boundary | Observed result | Evidence |
|---|---|---|
| Candidate → another candidate resume | Denied for download, patch, delete, and list | `tests/test_api.py::test_private_resume_boundaries_reject_cross_tenant_api_access` |
| Candidate → agency/admin routes | Denied | `tests/test_marketplace.py::test_role_boundaries_are_enforced_on_direct_api_requests` |
| Candidate → another user's jobs/applications | Denied | `tests/test_extended_api.py` |
| Agency verification before publication | Denied until admin verification | `tests/test_marketplace.py` |
| Agency workflow and candidate review | Allowed for tested agency membership | `tests/test_marketplace.py` |
| Multiple active agency memberships | Deterministic context selection | `tests/test_marketplace.py` |
| Super Admin moderation | Allowed through `is_admin` guard in tested flow | `tests/test_marketplace.py` |

The source currently has one administrative boolean (`is_admin`); Admin and Super Admin are not distinct backend roles. The full recruiter/manager matrix, membership removal effects, every protected interview/report/export path, and cross-agency manipulation matrix remain unverified.
