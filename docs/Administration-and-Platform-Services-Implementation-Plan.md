# Administration and Platform Services — implementation plan and audit

Status date: 2026-11-09

## Delivery approach

The repository already contained user, organization, agency, RBAC, billing,
privacy, workflow, webhook, worker, and health primitives. The missing risk was
not a blank feature area; it was the lack of one governance contract across
those primitives. The implementation therefore uses additive slices:

1. **Foundation:** formal requirements, domain permissions, lifecycle fields,
   security-event and usage-event persistence, audit metadata, and migration.
2. **Governance APIs:** validated user/organization/agency transitions,
   security center, audit integrity, scoped entitlements, notification
   preferences, consent records, retention policy, and operations controls.
3. **Runtime evidence:** login-failure events, worker timestamps/heartbeats,
   idempotent usage accounting, workflow review metadata, and health counters.
4. **Operator experience:** a role-aware platform control center, dedicated
   security/operations/privacy/workflow/usage/storage workspaces, and API
   client methods, while leaving legacy Operations routes available during
   compatibility migration.
5. **Verification:** focused tests, existing regression tests, TypeScript
   typecheck, Python compilation/lint, forward MySQL migration/drift checks,
   and migration-graph review. The destructive legacy rollback rehearsal is
   available separately with `MIGRATION_ROLLBACK_CHECK=1`.
6. **Release gates:** provider credentials, clean hosted-service startup,
   backup restore rehearsal, monitoring delivery, and legal/security approval
   remain evidence-based gates outside a source-only implementation pass.

## Implementation register

| Slice | Repository changes | Acceptance evidence |
|---|---|---|
| Role separation and scopes | `backend/rbac.py`, `backend/security.py`, `backend/api/admin.py`, legacy operations/billing routes | New role and permission definitions; platform endpoints and compatibility routes use domain permissions; role escalation tests retained. |
| Lifecycle governance | `backend/models.py`, `backend/api/platform_admin.py` | Transition maps reject invalid transitions; suspension/deactivation revokes sessions; owner self-approval is rejected. |
| Audit/security evidence | `backend/security.py`, `backend/platform_governance.py`, new models/routes | Hash-chain integrity endpoints; append-only security resolutions; failed login event recording. |
| Billing/metering | `backend/platform_governance.py`, `backend/subscription_service.py`, `backend/api/billing.py` | Unique subscriber/idempotency key; duplicate usage request returns `duplicate=true`; unlimited plans handle `-1`. |
| Operations | `backend/models.py`, `workers/runner.py`, `backend/api/platform_admin.py` | Task start/completion/heartbeat metadata; retry/cancel endpoints; queue and service health summaries. |
| Privacy/retention | `backend/api/platform_admin.py`, existing retention/legal-hold routes | Purpose/data-category consent and revocation events; policy upsert; existing legal-hold protections retained. |
| Frontend | `frontend/src/pages/PlatformAdministration.tsx`, `frontend/src/pages/PlatformModules.tsx`, `frontend/src/App.tsx`, `frontend/src/api.ts` | New `/admin/platform` page and dedicated governance workspaces; role-aware module links; TypeScript build passes. |
| Storage reconciliation | `backend/storage.py`, `backend/storage_manifest.py`, `backend/api/platform_admin.py`, `scripts/reconcile_storage.py` | Provider-neutral inventory, dry-run report, safe referenced-object backfill, unknown-object preservation, and regression coverage. |

## Audit of the existing implementation

### Confirmed strengths retained

- Existing backend authorization and tenant-isolation tests cover company,
  agency, candidate, and admin boundaries.
- Password hashing, session/CSRF checks, MFA, upload controls, encrypted
  webhook secrets, public-network webhook validation, retention cleanup, legal
  holds, and worker retry states were already present.
- Billing intentionally refuses paid checkout without a verified provider;
  the new entitlement path does not weaken that boundary.

### Gaps closed in this pass

- administrator roles are no longer limited to `admin`/`super_admin`;
- account/organization/agency lifecycle status is explicit and transition-
  validated;
- security events have structured operational fields and investigation history;
- new audit writes carry request/tenant/change context and a chain hash;
- usage can be recorded exactly once with an idempotency key;
- notifications, consent, retention policy, jobs, and health have governed
  administration endpoints;
- tenant-owned/versioned webhooks, provider-neutral SMS/push delivery with
  receipts, storage ownership manifests, and multi-category retention sweeps
  are now implemented;
- legacy storage references can be reconciled through an auditable dry-run/apply
  path without deleting or auto-claiming unknown objects;
- legacy analytics, workflow, and billing administration routes now enforce
  their domain permissions, so platform roles can use their intended modules
  without receiving unrelated access;
- the worker records timestamps needed for long-running-job inspection;
- platform operators have a dedicated frontend entry point and focused module
  workspaces.

### Remaining risks and planned next increments

| Priority | Next increment | Why it remains open |
|---|---|---|
| P0 release gate | Run Alembic migration and clean MySQL/Redis/Celery/Nginx deployment | Hosted-service startup and deployment evidence are external; the local MySQL migration rehearsal is part of this repository verification. |
| P0 release gate | Integrate and verify a payment provider | Provider credentials and webhook events are external state. |
| P1 | Resolve unknown/unreadable storage findings | The reconciliation tool safely preserves objects that lack an authoritative database reference or cannot be decrypted; operator mapping or approved cleanup is required for those findings. |
| P2 | Complete remaining compatibility-route UI extraction | New focused workspaces cover the governance domains; the older Operations/Admin shells remain for unrelated legacy features and can be retired incrementally. |
| P2 | Configure live SMS/push and backup/alert providers | The repository contains adapters and evidence fields, but no provider account or secret can be inferred locally. |

## Release checklist

- [x] Formal requirements and traceability added.
- [x] Focused governance tests added.
- [x] Storage reconciliation and dedicated platform module workspaces implemented and verified locally.
- [x] Python modules compile.
- [x] Frontend TypeScript typecheck passes.
- [ ] Run `alembic upgrade head` against the hosted clean MySQL instance (the isolated local MySQL migration rehearsal is automated by `scripts/check-migrations.py`).
- [ ] Start production compose and verify all health checks.
- [ ] Configure and test payment, email, webhook, backup, and alert providers.
- [ ] Perform external security/legal acceptance.
