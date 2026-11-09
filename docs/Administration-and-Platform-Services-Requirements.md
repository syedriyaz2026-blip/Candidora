# Administration and Platform Services — formal requirements

Status date: 2026-11-09

This specification converts the administration analysis into testable product
requirements. “Implemented” means the repository has a backend contract and
local regression evidence. Provider credentials, hosted infrastructure, and
legal approval are explicitly external acceptance gates.

## Principles and boundaries

1. Administration governs access, security, billing, privacy, and reliability;
   it does not bypass business ownership or required human approval.
2. Every administrative read and write is backend-authorized. Frontend hiding
   is only a usability feature.
3. Tenant-scoped data is filtered by organization/agency ownership or an
   explicit administrative scope. A missing scope is not global access.
4. State-changing governance operations are append-only evidence: state
   transitions and investigation updates create audit records; hard deletion
   is not used for account or evidence recovery.

## Requirements

| ID | Requirement / acceptance criteria | Status and evidence |
|---|---|---|
| ADM-001 | Provide separated platform roles: super administrator, operations administrator, security administrator, billing administrator, and support administrator. Roles must have domain permissions and cannot assign each other without super-admin authority. | Implemented in `backend/rbac.py`; role-assignment checks in `backend/api/admin.py`; coverage in `tests/test_security_regressions.py` and governance tests. |
| ADM-002 | Model user lifecycle as `REGISTERED`, `EMAIL_UNVERIFIED`, `ACTIVE`, `SUSPENDED`, `DEACTIVATED`, `LOCKED`, `DELETED`, or `RETAINED_FOR_LEGAL_REASON`, with validated transitions, reason, and session revocation. | Implemented by `POST /api/admin/users/{user_id}/lifecycle`; `User.account_status` is separate from `active`; covered by `tests/test_platform_governance.py`. |
| ADM-003 | Model organization lifecycle as `REGISTERED`, `PENDING_APPROVAL`, `ACTIVE`, `SUSPENDED`, `DISABLED`, or `CLOSED`; prevent owners from approving their own organization. | Implemented by `POST /api/admin/organizations/{organization_id}/lifecycle`; existing organization isolation tests remain the regression gate. |
| ADM-004 | Provide agency verification/moderation with decision, reason, reviewer, timestamp, documents reviewed, and next-review date. | Implemented by `POST /api/admin/agencies/{agency_id}/moderation`; persisted reviewer/evidence fields on `Agency`. |
| ADM-005 | Enforce permission domains and organization/agency scopes on the backend. | Implemented by granular permissions in `backend/rbac.py`, existing scoped access helpers, platform endpoints using permission dependencies, and domain-specific authorization on legacy analytics, workflow, and billing routes. |
| ADM-006 | Provide a security operations center with severity, actor, target, tenant, IP, user agent, request ID, action, and resolution evidence; record failed logins. | Implemented by `SecurityEvent`, append-only resolutions, `/api/admin/security/events`, and auth failure recording. |
| ADM-007 | Make audit evidence searchable and tamper-evident; include actor, target, tenant, request context, previous/new values, reason, approval reference, and a hash chain. | Implemented for new events by `security.audit`, with `/api/admin/audit/integrity`; legacy pre-chain rows are retained and reported as unsealed history. |
| ADM-008 | Enforce subscription entitlements and meter usage by feature, quantity, period, source action, and idempotency key. Retries and webhook replays must not double-count. | Implemented by `UsageEvent`, `SubscriptionService.consume_allotment_idempotent`, and `/api/admin/usage/events`; paid checkout remains provider-gated. |
| ADM-009 | Support notification category preferences and channels while keeping security notifications non-suppressible. | Implemented for category preference governance at `/api/admin/notifications/preferences/{user_id}`, SMS/push endpoint registration, provider-neutral delivery adapters, delivery receipts, and non-suppressible account/security delivery. Live provider credentials remain an external acceptance gate. |
| ADM-010 | Govern workflows with owner, version, approval state, test mode, timeout, retry/error policy, and idempotency scope; activation requires approval through the governed route. | Implemented additively on `WorkflowDefinition` and `POST /api/admin/workflows/{workflow_id}/review`; legacy builder routes remain compatibility routes and require migration to the governed flow. |
| ADM-011 | Expose background jobs with lifecycle/status, attempts, error, timestamps, heartbeat, correlation ID, and admin retry/cancel controls. | Implemented with `Task` operational metadata, worker writes, `/api/admin/operations/jobs`, retry/cancel routes, and health counters. |
| ADM-012 | Protect webhooks with HTTPS/public-network validation, encrypted signing secret, deterministic HMAC signature, delivery IDs, retries, and delivery history. | Implemented in `backend/webhooks.py`, including organization/agency ownership, event-version headers, scoped administration, delivery history, and retry behavior. |
| ADM-013 | Record consent by purpose, data category, version, source, and organization/agency/job context; record revocation as a new event. | Implemented by admin consent grant/revoke routes under `/api/admin/privacy/consents/{user_id}` and append-only `ConsentRecord`. |
| ADM-014 | Maintain data-type retention policies and prevent deletion while legal holds are active. | Implemented by the governed policy/report/sweep routes and worker support for accounts, resumes, interview evidence, messages, employee documents, candidate documents, and non-security notification history. Legal policy sign-off remains external. |
| ADM-015 | Expose storage operations: backend, byte usage where locally measurable, cleanup queue state, failures, and retention evidence. | Implemented by `GET /api/admin/operations/storage`, `POST /api/admin/operations/storage/reconcile`, and `scripts/reconcile_storage.py` (dry-run by default, `--apply` for referenced readable objects only). `StorageManifest` registration covers resume, employee, statutory, candidate, onboarding, billing, privacy, and tenant-branding references; unknown, unreadable, deleted, and pending-cleanup objects remain explicitly unclaimed for operator review. |
| ADM-016 | Expose production readiness for API, database, broker, worker, scheduler, storage, email, payment provider, migrations, backups, queue depth, and failures. | Implemented local API/database/Redis/storage/worker/scheduler/email/payment/failure checks and dashboard; backup restore, migration verification, and hosted-provider checks require deployment evidence. |
| ADM-017 | Provide a modular administration frontend organized around platform dashboard, security, users, organizations, agencies, audit, workflows, usage, privacy, storage, and health. | Implemented the role-aware platform control center plus dedicated `/admin/platform/security`, `/operations`, `/privacy`, `/workflows`, `/usage`, and `/storage` workspaces, with backend permission enforcement. Existing Operations and Admin pages remain compatibility surfaces for routes not yet migrated. |
| ADM-018 | Maintain cross-tenant, privilege-escalation, lifecycle, billing-idempotency, retention, workflow, webhook, and operations regression coverage. | Implemented focused governance tests and retained existing security/isolation suites; full production-provider and multi-service tests remain release gates. |

## External acceptance gates

The following cannot be truthfully marked complete from a local repository:

- real payment-provider checkout, webhook signing validation, refunds, taxes,
  and live subscription state transitions;
- hosted MySQL/Redis/Celery/Nginx startup and migration execution;
- backup restore rehearsal, disk/queue alert delivery, email/SMS/push provider
  delivery, and external penetration testing;
- organization-specific retention/legal sign-off and data-processing agreements.

These are release evidence requirements, not silently simulated application
features.
