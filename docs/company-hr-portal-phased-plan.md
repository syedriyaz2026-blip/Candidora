# Company/HR Portal phased implementation plan

## Phase 0 — baseline and policy decisions

Deliverables:

- Approve the company role/action/scope matrix.
- Freeze the public versus internal company-field contract.
- Define hiring-mode semantics and the legal/operational meaning of candidate consent, introduction ownership, fee eligibility, and agency access expiry.
- Run the existing SQLite suite, frontend checks, and guarded MySQL migration checks.

Exit criteria:

- Every sensitive Company/HR endpoint maps to a role, action, and scope.
- No policy decision is hidden in a generic dictionary or frontend-only rule.

## Phase 1 — hiring boundary (implemented)

Completed in this change:

- First-class hiring modes.
- Contract-bound multi-agency job shares.
- Agency acceptance and company revocation.
- Candidate consent grant/revoke.
- Agency candidate submission with source, ownership, duplicate, deadline, and limit rules.

Completed hardening in the current branch:

- Formal agency submission envelopes, consent request/decision records, placement and fee records.
- Contract-bound access checks on every agency read/write.
- Company-side offer approval surface and agency/company lifecycle links.

Remaining hardening:

- Add concurrency tests around share acceptance, max-submission limits, and duplicate application creation.
- Scheduled agency removal and contract-expiry revocation are now handled by the scheduler tick; add production worker monitoring and race tests.
- Company “Agency Partners” and agency share/assignment controls are now available in the workspace UI; richer agency-directory selection remains a UX improvement.

## Phase 2 — typed company identity and authorization

Deliverables:

- Normalize legal identity, brand identity, office, location, department, position, public benefits, policy, statutory, payroll, banking, and vendor domains.
- Add typed public/internal serializers with field-level redaction.
- Replace the remaining broad company route guards with resource/action/scope dependencies; the main job and employee query/mutation paths now use fail-closed scoped predicates.
- Enforce organization, department, location, assigned-job, and assigned-employee scopes in query builders.

Exit criteria:

- A hiring manager cannot read payroll or company settings.
- A finance user cannot change candidate pipeline decisions unless explicitly granted.
- Cross-organization reads and writes fail closed at both route and query layers.

## Phase 3 — recruitment, interviews, and offers (core workflow implemented)

Deliverables:

- Typed job requirements and versioned job snapshots.
- Pipeline stage owners, SLAs, reminders, rejection reasons, rollback permissions, and notifications.
- Structured scorecards, conflict declarations, independently assigned reviewers, blind in-progress feedback, duplicate-review protection, and configurable unanimous/majority panel aggregation.
- Offer draft, recruiter approval, manager approval, finance compensation approval, HR approval, send, acceptance, decline, correction, and expiry states.

Exit criteria:

- An offer cannot be sent without all required approvals.
- Every candidate-stage, interview, and offer mutation has an actor, reason, timestamp, and tenant.

## Phase 4 — onboarding and employee lifecycle (core workflow implemented)

Deliverables:

- Mandatory onboarding case creation after offer acceptance and an approved-case gate before employee creation.
- Candidate invitations, document checklist, upload/review/correction states, HR approval, and employee conversion.
- Same-user identity continuity and duplicate conversion protection.
- Payroll, attendance, leave, benefits, and employee self-service activation only after onboarding approval.

Exit criteria:

- No employee is created from an offer without a completed onboarding case.
- Candidate, resume, interview, consent, source, and offer history remain linked.

## Phase 5 — workforce, payroll, statutory, and analytics completion (core payroll controls implemented)

Deliverables:

- Tenant-scoped unified workforce calendar endpoint and complete leave/attendance state model.
- Payroll state machine, validation gate, immutable input snapshots, approval history, authorized reopen, and recalculation audit.
- Statutory filing lifecycle, immutable snapshots, reconciliation, restricted credentials, and correction workflow.
- Company dashboard recruitment metrics and modular agency/offer/interview controls are implemented; the final unified HR KPI surface remains.

Exit criteria:

- Payroll and statutory outputs are reproducible from immutable input snapshots.
- Every dashboard metric is defined, tenant-scoped, and traceable to a source query.

## Verification strategy

- Unit tests for state transitions, policy validation, redaction, and normalization.
- API tests for positive and negative role/scope/tenant cases.
- Concurrency tests for unique submissions, approvals, locks, and share limits.
- Browser tests for company, agency, candidate, onboarding, and employee journeys.
- SQLite for fast local feedback; MySQL for migration, foreign-key, locking, and production-parity evidence.
- Separate operational gates for Redis/Celery, providers, deployment, backups, restore, load, and security review.
