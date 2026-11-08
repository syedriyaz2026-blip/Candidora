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
4. **Operator experience:** a role-aware platform control center and API client
   methods, while leaving legacy Operations routes available during extraction.
5. **Verification:** focused tests, existing regression tests, TypeScript
   typecheck, Python compilation/lint, and migration-graph review.

## Implementation register

| Slice | Repository changes | Acceptance evidence |
|---|---|---|
| Role separation and scopes | `backend/rbac.py`, `backend/security.py`, `backend/api/admin.py` | New role and permission definitions; platform endpoints use `require_permission`; role escalation tests retained. |
| Lifecycle governance | `backend/models.py`, `backend/api/platform_admin.py` | Transition maps reject invalid transitions; suspension/deactivation revokes sessions; owner self-approval is rejected. |
| Audit/security evidence | `backend/security.py`, `backend/platform_governance.py`, new models/routes | Hash-chain integrity endpoints; append-only security resolutions; failed login event recording. |
| Billing/metering | `backend/platform_governance.py`, `backend/subscription_service.py`, `backend/api/billing.py` | Unique subscriber/idempotency key; duplicate usage request returns `duplicate=true`; unlimited plans handle `-1`. |
| Operations | `backend/models.py`, `workers/runner.py`, `backend/api/platform_admin.py` | Task start/completion/heartbeat metadata; retry/cancel endpoints; queue and service health summaries. |
| Privacy/retention | `backend/api/platform_admin.py`, existing retention/legal-hold routes | Purpose/data-category consent and revocation events; policy upsert; existing legal-hold protections retained. |
| Frontend | `frontend/src/pages/PlatformAdministration.tsx`, `frontend/src/App.tsx`, `frontend/src/api.ts` | New `/admin/platform` page; role-aware navigation; TypeScript build passes. |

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
- the worker records timestamps needed for long-running-job inspection;
- platform operators have a dedicated frontend entry point.

### Remaining risks and planned next increments

| Priority | Next increment | Why it remains open |
|---|---|---|
| P0 release gate | Run Alembic migration and clean MySQL/Redis/Celery/Nginx deployment | Local SQLite `create_all` proves model compatibility, not production startup. |
| P0 release gate | Integrate and verify a payment provider | Provider credentials and webhook events are external state. |
| P1 | Add tenant ownership/versioning to `WebhookConfig` and migrate delivery filtering | Existing webhooks are secure but platform-admin scoped rather than tenant-owned. |
| P1 | Add authoritative document manifest by organization/user/category | Storage byte attribution cannot be safely inferred from arbitrary object keys. |
| P1 | Extract Operations into dedicated frontend modules | Compatibility UI is still large; extraction should be incremental to avoid route regressions. |
| P1 | Add policy-backed retention sweeps for each record category | Existing worker currently covers the implemented resume/interview evidence paths. |
| P2 | Add SMS/push channels and provider delivery receipts | No provider adapters are configured in this repository. |

## Release checklist

- [x] Formal requirements and traceability added.
- [x] Focused governance tests added.
- [x] Python modules compile.
- [x] Frontend TypeScript typecheck passes.
- [ ] Run `alembic upgrade head` against a clean MySQL instance.
- [ ] Start production compose and verify all health checks.
- [ ] Configure and test payment, email, webhook, backup, and alert providers.
- [ ] Perform external security/legal acceptance.
