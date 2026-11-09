# Complete Platform Requirements Traceability

**Snapshot:** 2026-11-10 (IST)
**Repository:** `D:\JOB_AGENT`
**Status rule:** A feature is **implemented** only when the relevant frontend, API, persistence/validation, authorization, and test evidence exist. External provider, production, or infrastructure claims remain **unverified** until exercised in an authorized environment.

## Status legend

- **Implemented / locally verified** — code and bounded tests exist and pass locally.
- **Implemented / partial evidence** — meaningful code exists, but browser, concurrency, provider, or adversarial evidence is incomplete.
- **Partial** — some layers exist, but at least one required layer or workflow is missing.
- **Missing** — no authoritative implementation was found.
- **Blocked externally** — implementation depends on credentials, infrastructure, legal approval, or an official provider/API that is not available in this workspace.

## Requirement matrix

| Area | Current evidence | Status | Remaining acceptance gate |
|---|---|---|---|
| Public business website | `frontend/src/pages/Marketing.tsx`, SEO metadata, prerendered public routes, responsive marketing CSS | Implemented / partial evidence | Visual/accessibility review across authenticated and public representative viewports |
| Website lead capture | `backend/models.py`, `backend/api/marketing.py`, `backend/api/leads.py`, `frontend/src/pages/Marketing.tsx`, CRM admin tab, migration `be12345678901` | Implemented / locally verified | Browser form submission and approved email/CRM follow-up delivery |
| CRM pipelines | Lead status, type, assignment, follow-up, activities, conversion references, summary, audit events | Implemented / locally verified | Sales-owner workflow, reminders, opportunity/revenue model, support-ticket linkage |
| Registration and login | `backend/api/auth.py`, sessions, CSRF, email verification, OTP, MFA, recovery, role assignment | Implemented / partial evidence | Production secret rotation, trusted proxy policy, live email/SMS delivery, optional SSO decision |
| Role isolation | RBAC permissions, scope helpers, route-level ownership checks, adversarial tests | Implemented / partial evidence | Full role/resource matrix under MySQL concurrency and production ingress |
| Candidate profile and lifecycle | Candidate API/UI, privacy/consent, lifecycle events, onboarding bridge, employee source links | Implemented / locally verified | Browser workflow, concurrency, document verification provider and production retention evidence |
| Candidate subscriptions | Subscription plans, subscriptions, invoices, usage/allotments, free-plan activation | Implemented / partial evidence | Verified payment gateway, refunds, failed payment recovery, GST invoice rules, webhook replay tests |
| Resume management | Upload/download/delete, parsing, versions, comparison/quality, encrypted storage | Implemented / partial evidence | Production malware scanner/quarantine, OCR, parser sandbox/resource limits, PDF/template acceptance |
| AI resume and matching | Heuristic resume analysis, explainable matching, optional semantic provider, career advice endpoint | Implemented / partial evidence | Approved model/provider, cost controls, evaluation set, bias review, model/version audit |
| Job discovery and applications | Search/filtering, saved jobs/searches, public jobs, applications, status history, reminders/workflows | Implemented / locally verified | Search-scale measurements, browser coverage, provider handoff and notification delivery |
| ATS/recruitment pipeline | Job approvals, configurable recruitment/interview stages, recruiter/agency/company roles, scorecards, offer flow | Implemented / partial evidence | MySQL concurrency/idempotency, richer requisition/headcount/budget/cost-per-hire workflows |
| AI interview support | Preparation, round configuration, bounded session/report/review state, human review gates | Implemented / partial evidence | Approved model/provider, recording/evidence policy, live calendar/video integration, fairness review |
| Selection and offer-to-employee handoff | Offers, acceptance/decline/hire, onboarding cases, documents, employee source application/offer | Implemented / locally verified | Background/education verification vendor, e-signature, complete joining/no-show/withdrawal evidence |
| Employee master and lifecycle | Employee, documents, assets, projects, transfers, promotion/confirmation, separation/F&F foundations | Implemented / partial evidence | Full HR browser journey, asset/access integrations, letter generation and exit settlement certification |
| Attendance and timesheets | Attendance, regularization, shifts, projects/timesheets, approvals, reports | Implemented / locally verified | Biometric/device integration, mobile check-in policy, timezone/load testing, payroll reconciliation |
| Leave management | Policies, balances/grants, requests, approvals, encashment, holiday configuration | Implemented / locally verified | Multi-level/company-specific workflow browser coverage and statutory policy sign-off |
| Performance and monitoring | Performance services, reviews/KPI foundations, consent-gated workforce monitoring policy/device/session primitives | Implemented / partial evidence | Product policy, employee notice/consent, production telemetry controls, lawful monitoring review |
| Payroll processing | Salary structures/components, payroll runs/entries, advances/loans/adjustments, approvals, payslip/ESS foundations | Implemented / partial evidence | Finance/accounting/GL integration, bank files, failed transfer reconciliation, variance/load evidence |
| PF/ESI/EPFO | Configurable statutory profiles, PF/ESI calculations, challan/ECR/report preparation, evidence/status records | Implemented / partial evidence | Current rule versions, official portal/API authorization, state/establishment validation, filing evidence |
| Other statutory/tax | PT/LWF/TDS/configuration and compliance workflow foundations, financial year and registers | Implemented / partial evidence | State-wise rule catalog, Form 16/24Q generation verification, government filing distinction and legal review |
| HR/ESS/MSS | HR workspace, employee self-service, approvals, documents, leave/payroll visibility | Implemented / partial evidence | Full request/helpdesk/grievance/announcement/manager team surfaces and browser matrix |
| Agency and company portals | Agency verification, contracts, shares, submissions, placements, invoices, company hiring boundaries | Implemented / locally verified | Client account hierarchy, vendor/SLA management, commission/revenue analytics, browser coverage |
| Notifications and communication | In-app notifications, delivery records, email/OAuth/SMS/push endpoint primitives, preferences | Implemented / partial evidence | Approved SMTP/SMS/WhatsApp/push providers, bounce/suppression, retry/dead-letter and delivery monitoring |
| Reports and analytics | Dashboard/report routes, payroll/statutory/recruitment/operations summaries | Implemented / partial evidence | Complete role-specific exports, revenue/funnel/TAT/cost-per-hire analytics and performance baseline |
| Documents/contracts | Encrypted storage, secure uploads, employee/candidate docs, contracts, versions, retention/deletion tooling | Implemented / partial evidence | E-signature, expiry reminders, malware/OCR production services, backup/restore and access review |
| Vendor/client management | Agency/client contracts and vendor audit foundations | Partial | Vendor master, SLAs, vendor billing/payment, background-verification/payroll partner lifecycle |
| Billing and revenue | Plan/subscription/invoice/payment records and entitlement APIs | Implemented / partial evidence | Payment gateway, refunds/credit notes/reconciliation, GST correctness, verified webhook integration |
| Workflow engine | Governed definitions, execution/idempotency records, admin review/activation, workflow tests | Implemented / partial evidence | Conditional/parallel approvals, delegation, escalation/SLA, retry execution under real broker |
| Integrations | OAuth mail, public job adapters, calendar sync primitives, webhook metadata, provider contracts | Implemented / partial evidence | Official LinkedIn/job portals, banking, accounting, biometric, e-signature, government APIs and retry evidence |
| Mobile/PWA | Responsive frontend, manifest/SEO build, mobile navigation foundations | Partial | Dedicated mobile flows/PWA offline and push validation; native apps are not present |
| Platform operations | Admin health, storage reconciliation, retention, audit/security events, backup scripts, CI definitions | Implemented / partial evidence | Staging deployment, Redis/Celery, monitoring/alerts, backup restore/RPO/RTO, rollback and incident ownership |
| Security and privacy | RBAC, CSRF/session/MFA paths, CORS/CSP, upload controls, consent, retention, audit trails | Implemented / partial evidence | Production secret management/rotation, centralized rate limiting, penetration test, immutable audit sink, scanner deployment |
| Quality and documentation | Backend/frontend tests, migration checks, OpenAPI, API docs, roadmaps, release/readiness reports | Implemented / partial evidence | Hosted CI, Docker/Trivy/SBOM, browser role matrix, MySQL/Redis/provider/recovery drills |

## Current implementation slice

The 2026-11-10 slice closes the highest-priority website acquisition gap:

- Expanded `MarketingLead` into a bounded CRM record without accepting resumes, payroll data, or application data.
- Added consent-required public capture, honeypot handling, rate limiting, source/campaign/landing-path attribution, and an initial append-only activity record.
- Added lead type, status, assignment, follow-up, contact, conversion reference, and activity APIs under permissioned `/api/admin/leads` routes.
- Added `leads.read` and `leads.manage` RBAC permissions.
- Added the admin CRM Leads tab with status changes, activity logging, and pipeline summary counts.
- Added Alembic migration `be12345678901_crm_lead_management.py`, including canonical indexes and migration drift compatibility.
- Regenerated `docs/openapi.json` (667 paths, 816 operations at this snapshot).

## Required dependency order

1. Website conversion, CRM ownership, consent, and production contact configuration.
2. Candidate onboarding, subscriptions, resume/matching quality, and application evidence.
3. ATS approvals, interviews, offers, verification, and employee handoff.
4. Employee, attendance, leave, shifts, performance, ESS/MSS, and workforce policy.
5. Payroll, tax, statutory configuration/versioning, evidence, and reconciliation.
6. Billing/payment, vendor/client management, communication providers, and integrations.
7. Reports, mobile/PWA, operations, security hardening, disaster recovery, and release certification.

## Evidence recorded for this snapshot

- Targeted CRM/marketing backend tests passed, including consent, rate limiting, RBAC, filtering, status transitions, activities, and conversion guardrails.
- Python compilation and targeted Ruff checks passed.
- Isolated SQLite Alembic upgrade, downgrade/re-upgrade, and `alembic check` passed.
- Workspace MySQL migration rehearsal passed with upgrade, drift, rollback, re-upgrade, and timestamp-precision checks after correcting TEXT/JSON default and foreign-key-backed-index portability issues.
- Frontend typecheck passed.
- Frontend test suite passed: 30 tests.
- Frontend production build and 15 public SEO route validation passed.
- Docker/Compose, real MySQL, Redis/Celery, payment providers, government portals, external AI providers, production monitoring, and disaster recovery remain unverified in this workspace.

## Central development log

| Date | Change | Evidence | Release note |
|---|---|---|---|
| 2026-11-10 | Website CRM lead capture and admin pipeline implemented | Backend targeted tests, frontend typecheck/tests/build, SQLite migration drift check | Safe to merge locally; external contact/provider delivery still requires deployment verification |
| 2026-11-10 | MySQL CRM migration portability and rollback ordering corrected | Workspace MySQL upgrade/drift/rollback/re-upgrade/timestamp check passed | Migration path is verified locally; production rollout still requires approved deployment and backup evidence |
| Earlier | Candidate, agency, company/HR, payroll, statutory, security, SEO, workflow, storage, and governance foundations implemented | Existing requirement, audit, and release-readiness reports in `docs/roadmap/` | Several production/provider/concurrency gates remain open; do not present as fully production-certified |
