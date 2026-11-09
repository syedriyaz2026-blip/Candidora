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
| Configurable HR forms, validations, submissions, and transitions | `backend/api/forms.py`, `backend/models.py`, `frontend/src/components/FormDefinitionPanel.tsx` | Adapted and active |
| Employee family/insurance records and finalization | `backend/api/people.py`, `frontend/src/components/EmployeeBenefitsPanel.tsx` | Adapted and active; HR UI exposes save and finalization |
| Attendance, shifts, regularization | HR APIs and employee components | Adapted and active |
| Leave, grants, encashment | HR APIs/components and local migrations | Adapted and active |
| Payroll, salary, loans, advances, adjustments | HR APIs/components and local models | Adapted and active; local payroll runs, calculations, approvals, exports, advances, flexi, adjustments, and employee self-service are covered |
| Statutory and IT proof workflows | `backend/api/statutory.py`, HR components | Adapted and active; PF/ESI profiles, monthly batches, ECR/challan artifacts, IT declarations/proofs, forms, locations, holidays, and compliance dashboards are covered |
| Internal collaboration | `backend/api/messages.py`, `frontend/src/pages/Messages.tsx` | Implemented locally |
| External email/calendar integrations | `backend/api/outreach.py`, `frontend/src/pages/Outreach.tsx`, calendar adapters | Email templates, draft/review/send/cancel, authorization, and local task dispatch adapted; provider delivery remains optional |
| Vendor audit | `backend/api/vendor_audit.py`, `frontend/src/components/VendorAuditPanel.tsx` | Vendor review/finalization, documents, activities, comments, schedules, and compliance adapted and regression-tested |
| Reports and imports | `backend/api/people.py`, `backend/api/statutory.py`, report gallery/import panels | Workforce, attendance, leave, payroll, reimbursement, new-joinee reports, CSV export/date filters, employee CSV/XLSX import, statutory templates, and local exports adapted |
| Configurable forms and transitions | `backend/api/forms.py`, `frontend/src/components/FormDefinitionPanel.tsx` | Local definitions, validation metadata, submissions, transition decisions, and HR UI adapted |
| Compliance/document center and background ToDo work | `backend/api/people.py`, `backend/api/statutory.py`, `frontend/src/components/ComplianceSummary.tsx`, `ComplianceReviewQueue.tsx` | Organization-scoped documents, verification, expiry, statutory tasks, local scan jobs, and dashboard adapted |
| Performance/PMS and employee confirmation | `backend/api/people.py`, `frontend/src/components/PerformanceReviewQueue.tsx`, `EmployeeConfirmationPanel.tsx` | Cycles, reviews, ratings, approvals, confirmation decisions, letters, and self-service acknowledgement adapted |
| Employee release/reassignment and separation letters | `backend/api/people.py`, `frontend/src/components/EmployeeReleaseWorkflowPanel.tsx`, `ExitRelievingLetterPanel.tsx` | Local manager release/reassignment, exit workflow, relieving letters, and final settlement adapted |
| ESS time tracking and attendance manager operations | `backend/api/people.py`, `frontend/src/components/SelfServiceTimeTrackerPanel.tsx`, `TimeTrackerPanel.tsx` | Local submission, HR approval, enable/disable settings, and audit trail adapted |
| ESS dashboard, team overview, celebrations, documents, payslips, and requests | `backend/api/people.py`, `frontend/src/components/SelfServiceOverviewPanel.tsx`, `SelfServiceTeamOverviewPanel.tsx`, `SelfServiceDocumentCatalogPanel.tsx`, `SelfServicePayslipHistory.tsx` | Dashboard, duty/finance/team data, new joinees, wishes, document catalog/downloads, payslip export, and request views adapted |
| Blob/PDF utilities | `backend/api/resources.py`, `backend/api/admin.py` | Local private storage and HTML-to-PDF equivalent available; legacy report-rendering catalog is intentionally not file-for-file ported |
| File safety and upload scanning | Reference `Emanage_Utilities/Common/FileScanService.cs`; current `backend/upload_security.py` and upload routers | Local size/type/signature checks, optional bounded antivirus command, fail-closed quarantine behavior, and EICAR regression coverage adapted across supported upload paths |

Migration rule: reference code remains unchanged until the corresponding current-stack feature has an implementation, permission tests, local-database verification, and frontend verification. No .NET source is imported into the current application.
