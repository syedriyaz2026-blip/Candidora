# Module structure

The application is organized around user actions. Transport code stays thin, business rules belong in services, and persistence belongs in models.

| User action | Frontend | API boundary | Core backend |
| --- | --- | --- | --- |
| Sign in, register, manage sessions | `frontend/src/pages/*` | `backend/api/auth.py` | `backend/security.py`, `backend/rbac.py` |
| Set up profile and resume | `frontend/src/pages/Workspace.tsx` | `backend/api/resources.py` | `backend/resume_parser.py`, `backend/services.py` |
| Manage job-search roles | `frontend/src/pages/Roles.tsx` | `backend/api/jobs.py` | `backend/services.py`, `backend/matching.py` |
| Discover and review jobs | `frontend/src/pages/Jobs.tsx` | `backend/api/jobs.py` | `backend/adapters.py`, `backend/services.py` |
| Prepare and track applications | `frontend/src/pages/Workspace.tsx` | `backend/api/resources.py` | `backend/services.py` |
| Manage recruiter contacts and outreach | `frontend/src/pages/Outreach.tsx` | `backend/api/outreach.py` | `backend/emailer.py`, `backend/events.py` |
| Run schedules and inspect operations | `frontend/src/pages/Operations.tsx` | `backend/api/operations.py` | `scheduler/service.py`, `workers/runner.py` |
| Manage agency jobs and candidates | `frontend/src/pages/Agency.tsx` | `backend/api/agency.py` | `backend/rbac.py`, `backend/services.py` |
| Manage billing and entitlements | `frontend/src/pages/Billing.tsx` | `backend/api/billing.py` | `backend/subscription_service.py` |
| Administer users, agencies, and audit | `frontend/src/pages/Operations.tsx` | `backend/api/admin.py` | `backend/rbac.py`, `backend/security.py` |

## Boundary rules

1. `backend/api/` validates input, selects dependencies, and maps HTTP responses.
2. Services own workflows and external side effects.
3. `backend/models.py` is persistence-only; authorization belongs in `security.py` and `rbac.py`.
4. Frontend pages compose journeys; reusable controls belong in `frontend/src/components/`.
5. Add new functionality to the user-action family it serves instead of creating another catch-all module.

Physical module moves should happen one action family at a time, with import and API tests after each move.
