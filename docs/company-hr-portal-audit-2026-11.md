# Company/HR Portal audit — 2026-11-09

## Executive result

The repository has broad Company/HR coverage, but it is not complete against the supplied requirements. The highest-risk missing boundary was direct-versus-agency hiring: company jobs had lifecycle and organization ownership, but no first-class hiring mode, multi-agency assignment, acceptance state, candidate-consent gate, or auditable agency handover.

That boundary is now implemented in this change set. The remaining gaps are recorded below rather than being represented as complete.

## Evidence reviewed

- `backend/models.py`, `backend/schemas.py`
- `backend/api/company.py`, `backend/api/agency.py`, `backend/api/jobs.py`, `backend/api/people.py`
- `backend/rbac.py`, `backend/hr_access.py`, `backend/hr_approvals.py`, `backend/offer_workflow.py`, `backend/security.py`
- recruitment, HR, security, frontend, migration, and verification documents under `docs/`
- existing backend and frontend test suites

Local baseline observed during this audit:

- Frontend unit/component tests: 28 passing.
- Frontend TypeScript typecheck: passing.
- Focused Company↔Agency regression tests added here: 2 passing.
- Backend test execution is available through the system Python runtime; the checked-in `.venv` does not contain pytest.
- Fresh SQLite Alembic upgrade, downgrade, re-upgrade, and drift check pass on the current `az12345678901` head. The duplicate `aa12345678901` revision was reconciled into a linear marketing → PF-batches → PF-credentials chain.
- Production MySQL, Redis/Celery, provider, deployment, backup/restore, and load evidence remain external release gates.

## Requirement coverage matrix

| Requirement area | Status | Repository evidence / gap |
|---|---|---|
| Company identity | Partial | Organization/company profiles, units, positions, members, approvals, and public/internal metadata protections exist. Legal identity, tax, statutory, banking, and employer-branding fields are not yet normalized into separate domains. |
| Company roles and scopes | Implemented baseline / hardening ongoing | RBAC has roles, permissions, `UserRole` scopes, organization access helpers, and an `/api/hr/access-matrix` contract. Resource-specific unit/position/job scope enforcement remains a rollout task for legacy endpoints. |
| Job creation and lifecycle | Partial/strong | Company jobs, requirements, approval, expiry, publication, and lifecycle routes exist. Several recommended fields remain inside `details` or `requirements` dictionaries rather than typed columns. |
| Direct/agency hiring | Implemented in this change | Added `Job.hiring_mode`, `AgencyJobShare`, contract-bound sharing, agency acceptance, revocation, submission limits, deadlines, and mode enforcement. |
| Candidate consent/handover | Implemented in this change | Added candidate grant/revoke endpoints and an agency submission endpoint requiring a granted consent record. The company remains the application owner after handover. |
| Candidate pipeline | Partial/strong | Configurable recruitment stages and application decisions exist. The company application projection now exposes source, owner, consent, and agency identity, but the richer pipeline UI and SLA/scorecard reporting remain. |
| Interviews/evaluation | Implemented baseline / hardening ongoing | Interview sessions, reports, scheduling, completion, structured scorecards, and conflict-declaration rejection are present. Blind feedback and independent panel assignment remain. |
| Offers | Implemented | Company-owned offers now enter a recruiter → hiring manager → finance → HR approval chain before candidate delivery; candidate decision and expiry remain enforced. |
| Onboarding/conversion | Implemented | Accepted offers require an approved onboarding case and completed checklist before conversion; source links, duplicate checks, documents, and same-user continuity remain linked. |
| Employee management | Strong/partial | Employee directory, domains, documents, reporting lines, benefits, salary, leave, attendance, assets, transfers, and exits are present. Sensitive-domain field-level policy needs further role-matrix verification. |
| Payroll | Implemented baseline / hardening ongoing | Payroll runs now record immutable input snapshots, state history, approval decisions, paid state, and authorized reopen actions. MySQL locking and worker execution still require production validation. |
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

1. Roll the resource/action/scope matrix out to every legacy endpoint, including unit, position, assigned-job, and assigned-employee query filters.
2. Add typed job and company profile domains instead of relying on flexible JSON for sensitive fields.
3. Add independent interviewer assignment, blind feedback, and panel-level scorecard aggregation.
4. Add MySQL row-locking/concurrency tests around payroll and agency submission limits.
5. Normalize company dashboard metrics and complete dedicated agency-share/offer approval screens.
6. Run the complete cross-tenant, cross-role, agency-removal, contract-expiry, and document-redaction matrix on MySQL as well as SQLite.

## Release boundary

This audit is local source evidence, not a production certification. The repository’s existing verification record correctly keeps MySQL parity, broker/worker operation, built deployment, external providers, backup/restore, representative load, and legal/domain sign-off as separate gates.
