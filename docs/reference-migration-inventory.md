# Reference migration inventory

Source reviewed: `D:\Automation_UI\emanageadminapi-netcore`

The reference is a multi-project ASP.NET Core HRMS/payroll platform. It contains approximately 1,559 source and asset files across the API, business, data, domain, payroll, reporting, database, and utility projects. The current application is intentionally not a file-for-file port: its equivalent implementation uses FastAPI, SQLAlchemy/Alembic, React/TypeScript, and the local database configuration.

| Reference capability | Current application mapping | Initial status |
|---|---|---|
| Login, API authorization, permissions | `backend/api/auth.py`, `backend/security.py`, RBAC, portal roles | Adapted and active |
| Company and tenant administration | `backend/api/company.py`, `backend/api/hr_foundation.py`, organization-scoped queries | Adapted and active |
| Candidate recruitment and applications | `backend/api/jobs.py`, `frontend/src/pages/Jobs.tsx` | Adapted and active |
| Agency recruitment and company collaboration | `backend/api/agency.py`, `frontend/src/pages/Agency.tsx` | Adapted and active |
| Interview workflows and candidate sessions | `backend/interviews.py`, `backend/api/jobs.py`, agency/company APIs | Adapted; candidate flow under verification |
| Offers and offer decisions | `backend/api/people.py`, jobs/agency APIs | Adapted and active |
| Pre-onboarding candidate data, family/nominee/career details, documents | `backend/api/people.py` self-service onboarding/profile-section endpoints and `frontend/src/pages/EmployeeSelfService.tsx` | Candidate data/documents/profile sections adapted; official career transactions remain HR-controlled |
| HR employee master and onboarding queue | `backend/api/hr_foundation.py`, `backend/api/people.py`, `frontend/src/pages/HR.tsx` | Adapted and active |
| Employee self-service | `backend/api/people.py`, `frontend/src/pages/EmployeeSelfService.tsx` | Adapted and active |
| Attendance, shifts, regularization | HR APIs and employee components | Adapted and active |
| Leave, grants, encashment | HR APIs/components and local migrations | Adapted and active |
| Payroll, salary, loans, advances, adjustments | HR APIs/components and local models | Adapted; deeper parity review pending |
| Statutory and IT proof workflows | `backend/api/statutory.py`, HR components | Adapted; deeper parity review pending |
| Internal collaboration | `backend/api/messages.py`, `frontend/src/pages/Messages.tsx` | Implemented locally |
| External email/calendar integrations | outreach and calendar adapters | Optional integration; not required for local collaboration |
| Vendor audit, reports, imports, blob/PDF utilities | `backend/api/vendor_audit.py`, operations/resources/forms | Partial or differently scoped; requires separate parity slices |

Migration rule: reference code remains unchanged until the corresponding current-stack feature has an implementation, permission tests, local-database verification, and frontend verification. No .NET source is imported into the current application.
