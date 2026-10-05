# API Endpoint Inventory

OpenAPI generated from `backend.main:app` with the project virtual environment: **135 paths, 61 schemas**. The routers are `backend/api/auth.py`, `resources.py`, `jobs.py`, `agency.py`, `outreach.py`, `operations.py`, and `backend/oauth.py`.

| Area | Actual route groups | Auth/authorization | Data/side effects | Coverage |
|---|---|---|---|---|
| Auth/session | `/api/auth/*` | Public entry; session/CSRF after login | Users/sessions/auth attempts | Tested |
| Profile/resume/roles | `/api/profile`, `/api/resumes*`, `/api/roles*` | Candidate owner | DB + encrypted files | Tested |
| Sources/matching/jobs | `/api/sources*`, `/api/matching`, `/api/jobs*`, `/api/matches*` | Candidate owner/public published jobs | DB; adapter reads | Tested/partial |
| Applications/interviews | `/api/applications*` | Candidate owner; agency checks | DB lifecycle/events | Tested |
| Agency | `/api/agency/*`, `/api/public/jobs*` | Membership/approved agency | DB jobs/pipeline/workflows | Tested/partial |
| Outreach | `/api/connections*`, `/api/emails*` | Candidate owner + consent | DB; optional provider | Fixture tested; live unverified |
| Operations | scheduler, automation, notifications, dashboard, settings, privacy purpose catalog/consents, export/delete | Authenticated owner | DB/tasks/files | Tested/partial |
| Admin | `/api/admin/*` including retention eligibility and legal-hold lifecycle routes | `admin_user` | Moderation/users/workflows/audit/retention governance | Partial |
| Health/OAuth | `/api/health`, `/api/ready`, `/api/system-health`, OAuth routes | Health public; system health authenticated; provider flow | DB/optional Redis/provider | Partial |

For exact method/path/schema details, use the generated OpenAPI document from the running app; route source remains authoritative. Response contracts commonly use public-filtered row dictionaries, paginated `{items,total,page,page_size}`, or endpoint-specific objects. Errors use `detail`, with 422 validation, 401/403 auth, 404 ownership/resource, 409 conflicts, 413 size, 429 limits, and 500/503 dependency behavior.
