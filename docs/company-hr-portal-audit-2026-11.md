# Company/HR Portal audit — 2026-11-09

## Executive result

The repository has broad Company/HR coverage, but it is not complete against the supplied requirements. The highest-risk missing boundary was direct-versus-agency hiring: company jobs had lifecycle and organization ownership, but no first-class hiring mode, multi-agency assignment, acceptance state, candidate-consent gate, or auditable agency handover.

That boundary is now implemented in this change set. The remaining gaps are recorded below rather than being represented as complete.

## Evidence reviewed

- `backend/models.py`, `backend/schemas.py`
- `backend/api/company.py`, `backend/api/agency.py`, `backend/api/jobs.py`, `backend/api/people.py`
- `backend/rbac.py`, `backend/hr_access.py`, `backend/hr_approvals.py`, `backend/security.py`
- recruitment, HR, security, frontend, migration, and verification documents under `docs/`
- existing backend and frontend test suites

Local baseline observed during this audit:

- Frontend unit/component tests: 26 passing.
- Frontend TypeScript typecheck: passing.
- Focused Company↔Agency regression tests added here: 2 passing.
- Backend test execution is available through the system Python runtime; the checked-in `.venv` does not contain pytest.
- Production MySQL, Redis/Celery, provider, deployment, backup/restore, and load evidence remain external release gates.

## Requirement coverage matrix

| Requirement area | Status | Repository evidence / gap |
|---|---|---|
| Company identity | Partial | Organization/company profiles, units, positions, members, approvals, and public/internal metadata protections exist. Legal identity, tax, statutory, banking, and employer-branding fields are not yet normalized into separate domains. |
| Company roles and scopes | Partial | RBAC has roles, permissions, `UserRole` scopes, and organization checks. Company routes still rely heavily on the broad `company_user` gate; recruiter, hiring-manager, finance, and compliance resource scopes are not fully encoded. |
| Job creation and lifecycle | Partial/strong | Company jobs, requirements, approval, expiry, publication, and lifecycle routes exist. Several recommended fields remain inside `details` or `requirements` dictionaries rather than typed columns. |
| Direct/agency hiring | Implemented in this change | Added `Job.hiring_mode`, `AgencyJobShare`, contract-bound sharing, agency acceptance, revocation, submission limits, deadlines, and mode enforcement. |
| Candidate consent/handover | Implemented in this change | Added candidate grant/revoke endpoints and an agency submission endpoint requiring a granted consent record. The company remains the application owner after handover. |
| Candidate pipeline | Partial/strong | Configurable recruitment stages and application decisions exist. The company application projection now exposes source, owner, consent, and agency identity, but the richer pipeline UI and SLA/scorecard reporting remain. |
| Interviews/evaluation | Partial | Interview sessions, reports, reviews, scheduling, and completion exist. Independent interviewer scorecards, conflict declarations, and blind feedback are not complete. |
| Offers | Partial | Offers, candidate decisions, expiry, correction, and conversion exist. A strict recruiter → manager → finance → HR approval gate is not yet enforced. |
| Onboarding/conversion | Partial | `OnboardingCase`, employee source links, duplicate checks, and same-user conversion exist. Conversion still creates the employee directly; a complete case/document/review/approval workflow is still required. |
| Employee management | Strong/partial | Employee directory, domains, documents, reporting lines, benefits, salary, leave, attendance, assets, transfers, and exits are present. Sensitive-domain field-level policy needs further role-matrix verification. |
| Payroll | Partial/strong | Payroll runs, entries, salary structures, adjustments, advances, loans, payslips, PF, tax, and exports exist. The requested full monthly state machine and reopen/recalculate approval history are not uniformly enforced. |
| Leave/attendance | Strong/partial | Policies, requests, balances, shifts, attendance, regularization, imports, and payroll inputs exist. Unified workforce calendar and all requested operational states remain a product/UI completion item. |
| HR forms | Strong/partial | Dynamic definitions, submissions, validation, transitions, and self-service exist. Versioned form contracts and complete SLA/escalation coverage need consolidation. |
| Statutory compliance | Strong/partial | PF, tax, statutory configuration, locations, holidays, documents, dashboards, exports, and validation exist. Immutable filing snapshots, credential rotation, and a universal filing state machine remain. |
| Dashboards/reports | Partial | Workforce, attendance, payroll, compliance, audit, and report catalog endpoints exist. The complete company recruitment/HR/payroll/compliance KPI dashboard is not yet a single coherent surface. |
| Security/isolation | Strong/partial | Organization-scoped queries, RBAC, audit, redaction, secure links, and many regression tests exist. Company resource/action scopes and full cross-role matrices still require completion. |
| Frontend navigation | Partial | Company and HR workspaces contain the major capabilities, but HR remains a large tabbed surface and agency-share management is not yet a dedicated UI module. |

## Implemented scope

### Data model and migration

- `jobs.hiring_mode` with the supported values `DIRECT_ONLY`, `AGENCY_ONLY`, `DIRECT_AND_AGENCY`, `INTERNAL_REFERRAL`, and `CONFIDENTIAL`.
- `agency_job_shares` with organization, job, agency, contract, permissions, status, acceptance, deadline, submission limit, and revocation fields.
- Alembic revision `at12345678901_company_agency_job_shares.py`.

### API behavior

- Company creates, lists, and revokes job shares only within its organization and against an active, non-expired approved contract.
- Agency sees only its own pending/active shares and must accept a pending assignment.
- Candidate grants or revokes representation consent for a specific company job and agency.
- Agency candidate submission requires an active share, valid contract, supported hiring mode, candidate account, candidate-owned role, and a current granted consent record.
- Duplicate submissions, direct-application conflicts, expired deadlines, and submission-limit breaches return intentional `409` responses.
- Company application listings expose source, submitting party, current owner, consent status, and agency identifier without exposing unrelated tenant data.
- Public candidate job routes exclude internal, confidential, and agency-only hiring modes.

### Frontend

The company job form now captures the hiring mode so the business rule is visible at job creation time.

## Highest-priority remaining gaps

1. Encode a resource/action/scope matrix for company owner, HR administrator, recruiter, hiring manager, finance/payroll, compliance, and department manager roles.
2. Add typed job and company profile domains instead of relying on flexible JSON for sensitive fields.
3. Enforce formal offer approvals and persist approval history before sending offers.
4. Turn `OnboardingCase` into the mandatory bridge between offer acceptance and employee creation.
5. Complete interview scorecards with independent feedback and conflict declarations.
6. Implement payroll state transitions, locking, reopen authorization, recalculation, and audit snapshots.
7. Normalize company dashboard metrics and add the modular Company/HR frontend navigation.
8. Run the complete cross-tenant, cross-role, agency-removal, contract-expiry, and document-redaction matrix on MySQL as well as SQLite.

## Release boundary

This audit is local source evidence, not a production certification. The repository’s existing verification record correctly keeps MySQL parity, broker/worker operation, built deployment, external providers, backup/restore, representative load, and legal/domain sign-off as separate gates.
