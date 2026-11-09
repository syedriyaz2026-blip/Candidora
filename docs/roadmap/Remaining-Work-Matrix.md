# Remaining Work Matrix

**Snapshot date:** 2026-10-04  
**Baseline:** `docs/roadmap/Current-Source-Baseline.md`  
**Ordering:** Prompt Pack 125–138; statuses reflect the current source and the verification actually run in the baseline audit.

| Order | Prompt | Area | Current state | Evidence status | Next concrete action | Release impact |
|---:|---:|---|---|---|---|---|
| 125 | Current source baseline | Inventory, migration reconciliation, stale reports | Complete for this audit | VERIFIED: source inspection, migration head, backend/frontend checks recorded | Review this snapshot before modifying code | Informational gate |
| 126 | MySQL migration gate | Clean upgrade, drift, downgrade, timestamp precision | Fresh isolated MySQL upgrade, `alembic check`, downgrade to base, upgrade back to head, and the complete database suite pass; signed-link rollback guard is data-preserving | VERIFIED locally for isolated MySQL; production target and timestamp-specific workload evidence remain | Repeat against the approved staging target and capture timestamp/representative workload evidence | High |
| 127 | Authorization and tenant security | Candidate, agency roles, Super Admin, cross-tenant access | Deterministic multi-agency membership selection fixed in `backend/security.py`; direct private-resume cross-tenant regression now added; adversarial matrix not fully demonstrated | PARTIAL | Add direct API cross-tenant tests across remaining protected record types and role combinations | High |
| 128 | Application lifecycle | State machine, idempotency, concurrent transitions, offers | Core routes/models/tests exist | PARTIAL | Test retries and concurrency on MySQL; enforce conditional transitions where needed | High |
| 129 | Interviews and evidence | Rounds, human review, retries, evidence truthfulness | Configurable rounds and review models exist | PARTIAL | Verify ordering, review gates, expiry, repeated callbacks, and UI capture wording | High |
| 130 | Assessment artifacts | Portfolio/practical task requirement | No authoritative requirement or dedicated model found | NOT IN SCOPE pending confirmation | Preserve existing interview flow; request authoritative requirement if needed | Product decision |
| 131 | Resume processing | Parser safety, OCR, malware scan, optional semantic provider | Heuristic parsing and deterministic matching exist | IMPLEMENTED BUT UNVERIFIED for adversarial safety; optional capabilities disabled | Add bounded failure tests and document scanner/OCR/provider prerequisites | High |
| 132 | Discovery and handoff | Provider errors, dedupe, hostile URLs, application truth | Public adapters and manual handoff exist | PARTIAL | Run fixture failures and read-only public smoke tests; preserve manual restricted portals | Medium/High |
| 133 | Email and consent | OAuth/SMTP, consent, ambiguity, retries | Draft/provider paths, consent re-checks, opt-out suppression, and local notification delivery exist | LOCALLY VERIFIED / LIVE PROVIDER UNVERIFIED | Run controlled provider sandbox, bounce, and suppression tests with explicit credentials/recipient | High |
| 134 | Background runtime | Redis/Celery, scheduler, leases, retries, dead letters | Docker/Celery definitions and local polling mode exist | UNVERIFIED for real broker | Run isolated Docker/Redis/Celery synthetic workload and failure recovery | High |
| 135 | Account security | Recovery, verified email, MFA/SSO, key rotation, distributed limits | Password recovery, email verification, OTP sign-in, TOTP MFA, backup codes, admin-MFA enforcement, session/CSRF/password protections are implemented | LOCALLY VERIFIED / DEPLOYMENT PARTIAL | Configure key rotation, distributed limits, and any required SSO policy in the approved deployment | High |
| 136 | Privacy and storage | Retention, deletion, export, evidence access, malware state | Encryption, export, delete, and ownership paths exist | PARTIAL | Inventory data, add lifecycle/access tests, document unsupported scanner/retention policy | High |
| 137 | Operations | Images, CI, backup/restore, monitoring, rollback | Definitions and CI workflow exist; Compose renders, dependency audits, and SQLite migration upgrade/downgrade pass | UNVERIFIED | Run isolated container stack, MySQL/Redis backup-restore drill, monitoring, and rollback rehearsal | High |
| 138 | Release decision | Performance, accessibility, reliability, final matrix | Existing tests and build pass locally; several operational gates open | BLOCKED for production readiness | Measure targets and publish release acceptance/blocker reports after preceding work | Final gate |
| UI pass | Modern shell/accessibility foundation | Existing shell/components retained; skip link and reduced-motion support added | PARTIAL | Browser-width, screen-reader, and visual regression review remain | Medium |
| 140 | Production readiness | Configuration, security, reliability, recovery, deployment, and release certification | BLOCKED — RELEASE REQUIREMENTS NOT MET | Provision production HTTPS/secrets, Redis/Celery, backups/restore, monitoring, recovery, provider credentials, and measured capacity; then rerun release gates | Critical |
| 141 | Controlled deployment and smoke testing | Authorized deployment, post-deploy workflows, monitoring, rollback | DEPLOYMENT BLOCKED | Supply approved target/version, production configuration, backup/restore evidence, release authorization, and monitoring before deployment | Critical |
| 142 | Monitoring, incident response, reliability | Liveness/readiness split, sanitized request logs, operational plan, proposed alerts, runbooks, and isolated-test record added; production monitoring and alert delivery absent | BLOCKED — REQUIRED OPERATIONAL CONTROLS MISSING | Configure approved monitoring/alert routing, run broker/provider/recovery drills, assign incident owners, and verify staging before release | Critical |
| 143 | Automated regression and CI/CD quality gates | Backend/frontend suites and existing CI workflow verified locally/source-wise; strict format gate has 16 existing failures and hosted/service-dependent gates are unverified | REGRESSION GATES VERIFIED WITH LIMITATIONS | Format the identified files, run hosted CI, and complete browser, Docker, MySQL, Redis, provider, and recovery checks | High |
| 144 | Final acceptance and project handover | Handbook created from source and recorded evidence; product capabilities, roles, architecture, setup, APIs, data model, testing, security, operations, incidents, and roadmap documented | HANDOVER COMPLETE WITH DOCUMENTED GAPS | Assign owners and close infrastructure, production, E2E, historical-requirement, and recovery gaps | Critical |
| 145 | Prioritized roadmap and technical debt reduction | Evidence-backed P0–P4 backlog, milestones, security/data integrity roadmap, test/performance plan, feature intake, and release gates created | NOT IMPLEMENTATION; PLANNING COMPLETE WITH OPEN GATES | Execute P0 containment and obtain required infrastructure/owner decisions | Critical |
| 147 | End-to-end recruitment workflow validation | Sequential synthetic API candidate, agency, interview, and role-boundary workflows passed; browser E2E, parallel-safe fixtures, MySQL concurrency, broker/provider delivery remain unverified | PARTIALLY VERIFIED | Run seeded browser journeys, isolate parallel test databases, and complete MySQL/broker/provider validation | High |
| 148 | Application security hardening and threat modeling | Focused auth, OAuth, upload, response-filtering, and tenant tests passed; no confirmed exploit reproduced; deterministic agency context now covered; production security controls and full authorization matrix remain incomplete | IMPLEMENTED BUT NOT FULLY VERIFIED | Complete role/resource matrix, upload threat controls, secret rotation, MFA/recovery decisions, and production security evidence | Critical |
| 149 | Performance optimization and scalability validation | Bounded liveness smoke measured; no representative bottleneck or safe optimization confirmed; query plans, workload benchmarks, and production capacity remain unmeasured | BASELINE COMPLETED — NO CONFIRMED BOTTLENECK FIX REQUIRED | Run isolated seeded benchmark, capture query/resource evidence, then optimize one measured path | High |
| 150 | Deployment engineering and environment configuration | Architecture, environment reference, build/startup checks, migration plan, CI gates, and rollback runbook documented; no deployment target or production execution available | DOCUMENTATION AND LOCAL BUILD VALIDATION COMPLETED; ENVIRONMENTAL GAPS REMAIN | Obtain authorized staging target, run isolated container/migration/smoke/rollback checks, then reassess release gates | Critical |
| 151 | Backup integrity, disaster recovery, retention, and continuity | Database/file inventory, non-destructive storage manifests, SQLite/MySQL database backup tools, checksum verification, and automated tamper-detection tests are implemented; no approved backup destination, key escrow, retention policy, or isolated restore evidence available | LOCAL BACKUP INTEGRITY TOOLING VERIFIED; RECOVERY UNVERIFIED | Provision approved backups, verify checksum manifests, run isolated restore, approve RPO/RTO/retention, and monitor backup age/failures | Critical |
| 152 | API contract governance and integration validation | OpenAPI generation, route/schema/frontend client alignment, auth boundaries, error/pagination conventions, and focused API workflows reviewed; no confirmed contract defect found | API CONTRACTS VERIFIED WITHIN TESTED SCOPE | Add critical response contract snapshots, complete protected-resource matrix, and verify MySQL/browser/provider integrations | High |

## Evidence classification

- **VERIFIED:** behavior was exercised in this audit or is directly supported by an observed command result with a bounded scope.
- **IMPLEMENTED BUT UNVERIFIED:** current code and tests indicate a path exists, but the required environment or adversarial coverage was not exercised.
- **PARTIAL:** meaningful implementation exists, with known missing scenarios or safeguards.
- **MISSING:** required behavior is absent from the current source.
- **BLOCKED:** verification cannot proceed until the stated infrastructure, permissions, or requirement is supplied.
- **NOT IN SCOPE:** no recoverable requirement supports adding the feature; it remains a product decision rather than an implementation defect.

## Baseline command record

Executed from `D:\JOB_AGENT` on 2026-10-04:

```text
.venv\Scripts\alembic.exe heads
.venv\Scripts\alembic.exe history --verbose
.venv\Scripts\pytest.exe -q
```

Executed from `D:\JOB_AGENT\frontend`:

```text
npm test -- --run
npm run build
```

Executed for static checks:

```text
.venv\Scripts\ruff.exe check backend workers scheduler tests scripts
.venv\Scripts\ruff.exe format --check backend workers scheduler tests scripts
```

Observed results: Alembic head `l12345678901`; backend tests, the isolated 114-test MySQL suite, frontend tests/build, and application lint passed. Fresh SQLite and MySQL migration upgrade/downgrade/drift checks passed. Docker/Redis/Celery runtime, browser E2E, live provider, backup/restore drill, and production deployment remain unverified.

## Prompt 155 — secure file handling

| Area | Status | Evidence | Remaining work |
|---|---|---|---|
| Upload bounds and traversal defense | PASS locally | `backend/api/resources.py`, `backend/main.py`, targeted tests | Add production content-signature policy if required |
| Resume parser safety | PARTIAL | `backend/resume_parser.py`, targeted tests | Add isolated parser execution and dependency/resource hardening |
| Tenant authorization | PASS locally | `owned(...)`, cross-user download/delete tests | Complete production role/resource matrix |
| Malware/OCR/quarantine | PARTIAL | Deterministic signature/executable gates plus optional bounded fail-closed antivirus command and quarantine status are implemented | Deploy and verify a production scanner; add isolated parser/OCR resource controls if those capabilities are enabled |
| Storage consistency/retention | PARTIAL | Compensating upload unlink; delete unlink after commit | Add reconciliation, retention, purge verification, and recovery tests |

## Prompt 157 — notification reliability

| Area | Status | Evidence | Remaining work |
|---|---|---|---|
| In-app event consistency | PASS locally | Business handlers, `notify()`, API notification tests | Verify under MySQL concurrency |
| Email state and ambiguity | PARTIAL | `backend/emailer.py`, `workers/runner.py`, and tests cover consent re-check, opt-out suppression, and ambiguous-send action-required state | Run approved provider sandbox and bounce/suppression tests |
| Duplicate notification creation | PARTIAL | Deterministic dedupe lookup plus unique `(user_id, dedupe_key)` index for non-null keys; legacy null-key notifications remain supported | Monitor migration and verify multi-worker contention under production-like load |
| Worker/retry reliability | PARTIAL | `workers/runner.py`, bounded task attempts, opt-out/inactive-account suppression | Verify broker, multi-worker crash recovery, and queue monitoring |

## Prompt 158 — audit trails and security events

| Area | Status | Evidence | Remaining work |
|---|---|---|---|
| Business audit records | PARTIAL | `Audit` model and shared `audit()` helper | Complete event inventory and outcome/correlation policy |
| Admin authorization/accountability | PASS locally | Admin dependencies and audit calls; protected endpoint tests | Verify full failure-event coverage |
| Security event logging | IMPROVED / LOCALLY VERIFIED | Sanitized request logger, auth guards, and global correlated 401/403 `SecurityEvent` persistence in `backend/main.py`; focused regression covers request ID correlation and chain compatibility | Validate event volume, trusted-proxy identity, and alert routing in the approved deployment |
| Tamper resistance/retention | MISSING | No hash chain, WORM sink, or retention policy | Choose operational storage, access, retention, and legal policy |

## Prompt 159 — API abuse prevention

| Area | Status | Evidence | Remaining work |
|---|---|---|---|
| Authentication throttling | PASS locally / PARTIAL deployment | `AuthAttempt`, dummy hash, threshold test | Configure trusted proxy and deployment-wide policy |
| Request/resource bounds | PASS locally / PARTIAL operations | Middleware, parser, pagination, quotas | Measure CPU/storage concurrency and add approved quotas if needed |
| Provider abuse controls | PARTIAL | Ownership, consent, quotas, bounded retries | Verify sandbox behavior and provider-specific limits |
| Distributed rate limiting/observability | MISSING | No shared limiter or active abuse metrics | Add approved ingress/shared limiter and monitoring |

## Prompt 160 — privacy and data lifecycle

| Area | Status | Evidence | Remaining work |
|---|---|---|---|
| Personal-data inventory/access | PARTIAL | Models, ownership helpers, export and agency paths | Complete protected-resource matrix and revoked-job checks |
| Account export | PASS locally / PARTIAL policy | Authenticated owner export and filtered serializer | Define schema, size, audit, and artifact policy |
| Account/file deletion | PARTIAL | Password confirmation, DB cascades, file unlink | Add approved retryable cleanup/reconciliation design |
| Retention/anonymization/consent history | PARTIAL implementation / policy | Append-only purpose/version consent ledger is implemented; authorized durations and automated downstream policy are absent | Obtain owner/legal requirements before automation |

## Prompt 169 — data integrity reconciliation

| Area | Status | Evidence | Remaining work |
|---|---|---|---|
| Authoritative model and integrity register | PASS locally | Prompt-169 model and rule documents | Validate against an isolated populated target |
| Read-only diagnostic guard | PASS locally | `scripts/reconcile-read-only.py` refusal and static checks | Add database privilege and timeout enforcement |
| Cross-entity and file reconciliation | PARTIAL | Bounded counts, duplicate membership and resume-object checks | Expand checks and run approved MySQL evidence |
| Safe repair governance | PARTIAL | Approval-gated repair plan; no destructive automation | Implement deletion outbox, quarantine, and policy-led repair |
