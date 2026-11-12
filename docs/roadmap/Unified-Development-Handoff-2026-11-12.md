# Candidora unified development handoff

This chat is the continuation point for Candidora development in `D:/JOB_AGENT`. The project inventory on 12 November 2026 contained **26 project chats: 2 active and 24 archived**. The retained chat is **Candidora Platform Integration Handoff**, ID `01a1d0b9-1c84-7f90-ba60-9aabe3f4997c`. It is a fork of **JOB_AGENT — Unified Project Record**. The other active chat was **rEPLACING**.

## Preserved source material

The private local backup is `C:/Users/RiyazBashaSyed/.codex/exports/JOB_AGENT-2026-11-12/`. It is outside the repository because conversations may contain private operational data.

- `manifest.json`: exact titles, IDs and original archive state of all 26 project chats.
- `backup-verification.json`: file paths, byte counts and verified SHA-256 hashes for all 26 transcripts and 6 historical helper-agent transcripts.
- `message-index.json` and `messages/`: extracted user and assistant messages, including oversized conversations which the app history reader could not return completely.
- `per-chat-work-register.json`: each project chat's latest request and latest recorded completion/pending reports, kept as historical claims for reconciliation.
- `attachment-index.json` and `attachments/`: 71 copied attachment files with verified hashes; no referenced attachment folder was missing.
- `transcripts/`: original transcript copies, including compressed older histories.

The extracted record contains 7,683 user messages and 7,404 assistant messages across the primary and historical helper records. These are raw record counts, not unique requirements: forked histories and repeated requests are included. The current chat backup is a point-in-time snapshot. Historical instructions are evidence; current user instructions govern further actions.

The supported app deletion operation deleted **24 project chats** after backup. A complete paginated inventory then verified **one active chat** (this continuation) and **one archived chat**, **JOB_AGENT — Unified Project Record**. The app refused to delete the archived source because this continuation's forked history references it. That dependency has not been bypassed. `deletion-log.json` contains each actual result. Repository files, database data and the private backup were not deleted.

## Requirements carried forward

The primary customer journey remains website, lead capture, role-specific registration, subscription, candidate profile and resumes, job discovery, applications, interviews, selection and offers, onboarding, employee management, attendance, timesheets, leave, shifts, payroll, statutory compliance and separation. Candidate-to-employee conversion must reuse verified records without duplicate entry.

The expanded scope also includes CRM, configurable ATS and approvals, role/industry/subject taxonomy, AI-assisted assessments with human decision review, vendor/client operations, document/contract lifecycle, benefits, performance, billing, integrations, reporting, support, platform operations and recovery. The attached master directive covers 27 service modules and 14 portal audiences. All original attachments remain in the private backup; the service catalogue alone does not implement their requirements.

Working credentials and established authentication must be preserved. Enforce resource authorization, tenant isolation, consent, validation, auditable transitions and privacy-aware projections. A feature requires functional UI, API, database persistence, appropriate authorization and successful tests; an attractive screen or a service entitlement is insufficient.

## Design decisions and separate marketing context

- In this development history, the requested application palette follows the cream, charcoal and orange marketing direction, replacing green.
- The final instruction for the homepage story replaces earlier floating circles and scroll-driven cards with clean, automatically advancing sequential panels. Maintain responsive alignment and readable content.
- Login should begin with portal selection, provide a back action, candidate signup and password visibility controls while preserving account authentication.
- Marketing claims must match operational capabilities. Illustrative records must be clearly identified and must not expose private candidate or employee data.
- **Pre-Marketing** records a separately deployed blue/white/navy marketing site and a separate nested marketing repository. Preserve that source context separately; its design and deployment statements do not prove the main platform changed. The latest request is to consolidate project chats into one.

## Completed work reported by the source chats

These are bounded historical implementation reports, not a new production certification.

| Area | Work recorded | Strongest current reference |
|---|---|---|
| Candidate | Profile/resume, consent, sharing, applications, onboarding/document checks, withdrawal, messaging and employee activation surfaces | `Candidate-Portal-Implementation-Roadmap.md`; module connectivity audit |
| Company and HR | Scoped recruitment, configured interview panels, blind feedback, offers, employee/ESS, leave/attendance and workflow controls | Company/HR requirements; local SQL verification; module connectivity audit |
| Agency | Membership/assignments, consented submissions, contracts/versioning, placement/handover, invoices and commercial transitions | Agency requirements, implementation plan and audit |
| Payroll/statutory | Payroll review/correction/import persistence, PF batches, configuration, declarations and reports | Module connectivity audit; payroll/statutory connectivity regressions |
| Administration | Security, operations, privacy, retention, workflow inspection, storage inventory, usage and tenant-scoped controls | Administration/platform requirements; module connectivity audit |
| CRM/billing | Lead assignment/follow-up/conversion, invoice scope, current-period usage, subscriber scope and capability-aware billing | CRM/billing and subscriber regression tests |
| Catalogue | 27 services, hierarchical descriptions, entitlements, activation and discovery graph; authenticated catalogue UI | `Service-Catalogue.md`; service catalogue regressions |
| Marketing/SEO | Public routes, job projections, metadata, prerendering, sitemap/robots, consent-aware analytics; separate service marketing pages | `SEO.md`; marketing build and module connectivity audit |
| Security | Authentication/MFA/session controls, RBAC, upload/SSRF safeguards, headers, scan workflows and runbooks | Security reports; scoped tests; external verification still open |

The 11 November integration evidence records 97 frontend tests across 18 files, a passing TypeScript build, 15 prerendered public routes, 63 selected backend tests, a 5-test agency follow-up and 10 E2E tests against an isolated migrated SQLite database. These results apply to that revision and scope; rerun affected checks after new changes. The repository started this consolidation clean at `46f0bf8` (`feat: connect platform modules and workflows`).

Some older chats say that only external work remains. The newer 27-module inventory contradicts that broad claim: there are still missing local workflows. Use the bounded evidence and outstanding items below.

## Consolidated pending development

| Priority | Work | Completion evidence required | Current state |
|---|---|---|---|
| P0 | Resource/tenant isolation, especially relationship scope and legacy organization/job/employee endpoints | Negative cross-tenant/role tests; authorized flows preserved | Relationship scope fixes verified; complete legacy endpoint matrix remains open |
| P0 | Confirmation approval must respect canonical onboarding requirements | Accepted-offer checklist/linkage checks, independent approvals-only actor, transactional activation/ledger and rollback tests | Next slice: source inspection found confirmation can activate a linked employee before onboarding approval; runtime reproduction pending |
| P0 | Distinct interview retry attempts with preserved answers, human reviews and nonrepeating questions | Migration, authorized retry API, candidate/HR UI and regression tests | Implemented and verified; provider delivery and universal role coverage remain separate |
| P0 | Connect business writes to the entity relationship ledger | Transactional application, assignment, interview, offer, onboarding and staffing projections with rollback/idempotency tests | Direct application and canonical employee handoff now connected; assignment/interview/offer/staffing coverage remains partial |
| P1 | Agency-owner billing management without fabricated membership | Owner success and recruiter/other-tenant denial tests across billing/catalogue | Completed and verified in this chat; external settlement remains separate |
| P1 | Support-ticket workflow | Scoped persistence, requester/admin UI, replies, assignment, status/audit tests | Implemented and verified; broader knowledge management remains open |
| P1 | Payroll/statutory completeness | Reconciliation, ESI lifecycle, register mapping/import/recovery, approved correction and filing-evidence tests | Partial; do not equate preparation/payment with government filing |
| P1 | Reusable workflow versioning | Applications pinned to versions; stages, tasks, approvals, deadlines, delegation and transition validation | Partial |
| P1 | Staffing/vendor/audit/client operations | Deployment/provider/employer relationships, bench/utilization, vendor operations, audit cases/corrective actions and corporate delivery UI/API | Partial |
| P1 | Candidate/assessment coverage | All role/industry/subject imports, scheduling, attempt integrity, role-specific evaluation and accessible candidate delivery | Partial; universal completeness unverified |
| P1 | Billing, finance, contract and benefits breadth | Provider-independent accounting/reconciliation, renewal, benefits and document workflows with authorization | Partial |
| P1 | Missing catalogue services | Dedicated UI/API/data workflows for the seven remaining catalogue-only modules listed below | Open; catalogue activation is not implementation |
| P1 | Repository-wide regression and migration evidence | Current frontend/backend, upgrade/downgrade/drift, role E2E and API contracts | Current batch verified below; broader production and external-provider validation remains open |
| P1 | Operational resilience | Local restore drill, worker retry/recovery, failure injection, concurrency and load measurements | Partial/unverified |
| P2 | Marketing truthfulness and accessibility | Real capability inventory, lead persistence, role portal links, responsive/keyboard/contrast checks | Requires reconciliation of the two marketing surfaces |
| P2 | Reports and cross-module analytics | Permission-scoped data, filters/exports and reconciled operational metrics | Partial |

Eight modules were catalogue-only at the latest audit: M11 GCC/Nano-GCC, M12 international recruitment, M13 learning/training, M14 apprenticeship, M20 IT/offshore/managed services, M22 patient support, M23 Zoho consulting/integration, and M25 support/knowledge management. A first support-ticket slice does not complete M25. The other 19 modules have partial operational implementations; none is declared universally complete by this handoff.

The 12 November support implementation moves **M25 to partial operational implementation**, yielding **20 partial modules and 7 catalogue-only modules**. Knowledge-base publishing, SLA/escalation, satisfaction reporting and external support communications remain open. This count describes breadth of implemented surfaces, not production readiness.

## External dependencies and release gates

Live payment/bank settlement, government filing acknowledgements, calendar/email/SMS/WhatsApp delivery, biometric devices, background verification, insurance, e-signature and Zoho integrations require configured and authorized providers plus operation-specific evidence. Statutory rules require maintained effective-dated configuration and authoritative regulatory validation. No live filing, transfer or legal compliance certification is implied.

Production MySQL/Redis/Celery parity, encrypted storage/scanning, secrets/DNS/TLS, monitoring, backup recovery, load testing, independent security testing and deployment/rollback remain release gates where not backed by current evidence. A local SQLite test cannot certify production concurrency or external delivery.

## Current execution record

The active development goal is retained in this chat. Independent workers completed interview retries, agency-owner billing authorization, lifecycle relationship callbacks and the support-ticket slice. Follow-up reviews cover legacy authorization and statutory evidence enforcement. The coordinating agent owns consolidation, relationship scope review, database parity, integration and final checks. Do not close the overall development goal merely because an audit or individual slice finishes.

### Accepted fixes on 12 November

- Billing: exact agency ownership now authorizes the agency subscriber without creating membership or role grants. Recruiters and other tenants remain restricted. The UI requires a fresh explicit management capability and clears invoice details when access changes. Worker evidence: 62 selected backend tests and 18 billing/catalogue UI tests passed; TypeScript and scoped Ruff passed.
- Relationship scope: validate tenant and agency conflicts after collecting endpoints, requested scope and consent; reject incomplete scope and nonexistent provider organizations; check consent against job/application identity; stop selecting a random agency from a person's memberships. Scoped administrators no longer receive global ledger access. Employees see their own linked employee records rather than the whole organization. Apply visibility before the 200-record cap so another tenant cannot crowd out authorized history. Evidence: 14 relationship and company/agency boundary tests passed; scoped Ruff passed.
- Combined frontend checkpoint: TypeScript and 117 tests across 19 files passed before the support UI test addition. A complete post-integration gate remains pending.
- Full repository Ruff inspection found one existing import-format finding in `backend/api/people.py`; the import block was corrected without behavior changes. Python compilation passed.
- Added a real-browser support test covering ticket creation, requester reply, operator assignment, status changes, support reply, resolution, persisted requester view and mobile screenshot. The complete 11-test browser run passed, followed by a support-only visual run after improving screenshot readiness checks.
- Support implementation: `/support` and `/admin/support` provide requester and authorized operator workspaces. Tickets have server-derived tenant scope, version-checked replies/assignment/transitions, controlled assignees and audit history. Worker verification: 54 selected backend tests, then 25 final support-scope tests; 8 UI tests; full SQLite upgrade and support downgrade/re-upgrade passed. No internal-note feature is implied: conversation replies are explicitly shared; audit reasons are administrator-only.
- Combined frontend gate after support tests: **125 tests across 20 files**, TypeScript and the production build passed. Public SEO validation passed for 15 routes.
- Isolated full browser gate: **11 tests passed in 3 minutes**, including support, recruitment, HR, CRM, billing, catalogue, candidate lifecycle and realtime/session security. Screenshot timing was then tightened to wait for refreshed content and completed sidebar transitions; the support-only visual recheck passed (1 test, 20.1 seconds), with desktop/mobile screenshots inspected.
- Interview retries: a distinct attempt preserves prior answers, reviews and reports; authorized reviewers can retry eligible closed attempts, with exactly the configured number of nonrepeated questions or a 409 response when inventory is insufficient. Concurrent retries return one success and one conflict. Worker evidence: 71 backend tests, 19 UI tests, TypeScript and Ruff passed. See `Interview-Retry-Attempts-Development-2026-11-12.md`.
- Lifecycle ledger: direct application creation and accepted-offer/onboarding employee identity bridges are emitted transactionally. Active employment is recorded only after the approved employee activation workflow. Callback gaps for already-ONBOARDING/EMPLOYEE candidates are closed without duplicate events or employees. Evidence: original 69-test slice and final 63-test callback follow-up passed. See `Lifecycle-Relationship-Emissions-2026-11-12.md`.
- Full backend checkpoint: **536 tests ran: 534 passed, 2 failed**. The failures were an API-to-API billing import and a stale expected migration head. Billing/catalogue now use `backend/subscriber_resolver.py`; its 64-test follow-up passed. Migration expectations were updated and schema checks expanded; final migration evidence is recorded below. This checkpoint predates the later focused legacy-security/statutory changes and is not represented as a final all-green full-suite run.
- Database repair: new `cm12345678901` reconciles catalogue/relationship indexes and SQLite's missing universal job-role foreign key. Orphaned references block upgrade instead of being silently removed, and existing job children survive table reconstruction. Historical catalogue rollback routines now drop tables with their constraints rather than dropping FK-supporting indexes first. The checks exposed these issues and are being rerun after correction.
- Backup handling: missing/failed/timed-out MySQL dump processes no longer leave misleading incomplete artifacts; existing backup files cannot be overwritten by the helper. Missing executable, partial timeout, preservation and checksum/tamper tests passed.
- Legacy authorization: transferred job authors cannot read their previous organization's jobs; administrative application reads require the actual scoped admin grant; approval list/mutation permissions are organization-scoped. Fixed the duplicate audit argument that blocked authorized approval decisions. Worker evidence: 32 selected checks and a final 12-test security selection passed.
- Statutory evidence: all 43 legacy central operations enforce their canonical permissions, and configuration aliases enforce document/report permissions. Portal-ready and validation-failed PF records remain pending. Preparation endpoints reject injected filing/payment/acknowledgement claims and explicitly return unverified filing/payment state. The UI separates these states. Evidence: 25 new API tests, 48 existing checks with the corrected assertion separately rerun, and 10 selected UI tests passed. See `Statutory-Evidence-Boundaries-2026-11-12.md`.
- Final migration gate: **MySQL upgrade, drift check, downgrade to base, re-upgrade, second drift check and microsecond precision all passed**. The final SQLite/migration/backup/domain-boundary selection passed **13 tests**, including preservation of real child records and rejection of orphaned job-role links.
- Final browser gate after statutory and legacy changes: **11 tests passed in 2.8 minutes** against another fresh migrated SQLite database. Frontend gate: **128 tests across 21 files**, TypeScript, build and 15 SEO routes passed. A pre-existing asynchronous retention-test assertion now waits for the requested report refresh; no product behavior was changed by that test fix.
- Dependency audits: `pip-audit -r requirements.lock --disable-pip` reported no known vulnerabilities; `npm audit --omit=dev --audit-level=high` reported zero vulnerabilities. These package scans are not a substitute for a full penetration test.
- Employee privacy: a reproduced peer-insurance disclosure was corrected at the shared employee visibility boundary. Ordinary employees can read their own linked records; only employee-permission grants contribute wider scopes, and unrelated roles cannot expand them. Insurance, benefits, bank profile sections, assets and employee lists are covered. Worker evidence: **39 checks passed**, including 17 new visibility cases and preserved ESS/HR flows; a broader final HR run is recorded separately.
- Reproducible frontend verification: the installed workspace tool versions differed from the lockfile. A separate clean `npm ci` under `.runtime/tests/frontend-lock-parity-20261112` used the locked Vite 8.3.5 and Vitest 5.1.0 without modifying the running workspace dependencies. Its TypeScript/production build, SEO route validation and **128 tests across 21 files passed**.
- CI formatting: Ruff lint and formatting checks pass across backend/workers/scheduler/tests/scripts. Formatting normalized 78 files; AST comparison across all 190 Python files found **zero syntax-tree changes**. Pure formatting is separated into its own Git commit. Whitespace checks passed using the repository's line-ending settings.
- Local preview activation: upgraded the existing development MySQL database from `cj12345678901` to `cm12345678901`, with a new checksum-verified logical backup. Row counts across **189 pre-existing tables** and all account password hashes were unchanged. Schema parity and API readiness passed; new retry/support routes were loaded and unauthenticated support access returned 401. This is a local development activation, not production deployment. Private evidence is `.runtime/tests/unified-preview-activation-20261112.json`; backup is `.runtime/backups/pre-unified-activation-20261112T180959Z.sql`.
- Broader HR/security validation after the shared employee-visibility fix: **164 tests passed**, with zero errors/failures. This includes the full HR platform tests, payroll/statutory connectivity, security regressions and all 17 employee-visibility cases.
- The second long-running backend snapshot ran 627 tests and ended with 603 passes, one failure and 23 setup errors. Tracebacks confirmed outdated assertions loaded before concurrent test corrections: the PF response gained explicit verification fields, and statutory document creation returns 201. No production code change was needed for those errors. The final frozen-code run below supersedes this intermediate snapshot; the snapshot is retained for auditability.
- Final frozen application gate: **644 backend tests passed, zero failures/errors/skips, in 487.4 seconds**. Four isolated SQLite worker processes ran the complete suite; test tooling was installed only under ignored `.runtime/pytest-tools`. JUnit evidence is `.runtime/tests/unified-frozen-backend-20261112.xml`. A final HR browser recheck after the employee-visibility change also passed (1 test, 18 seconds).
- CI compatibility: the MySQL CI reset now uses the guarded migration rehearsal instead of circular-FK `metadata.drop_all`. Its target resolver accepts only the explicitly configured local `jobagent_test` database in testing mode, or the existing strictly guarded local-development source-to-test mapping. Seven target safety tests and three cross-database lifecycle rollback checks passed on SQLite. The three rollback checks and source-key compatibility check also passed against real MySQL (**4 tests, 199 seconds**); the SQLite-specific driver-state assertion remains enforced on SQLite. This correction changes test portability, not application behavior.
- Final CI-path rehearsal: after the real MySQL rollback tests populated the isolated database, the updated CI entry point successfully reset that test database, upgraded to head, passed schema parity, downgraded to base, re-upgraded, passed parity again and retained timestamp precision. The live development database was not reset. Evidence: `.runtime/tests/unified-ci-migrations-20261112.log`.

### Explicit follow-up boundaries

The onboarding hooks above do not cover `hr_foundation.py`'s separate employee-confirmation approval route. The follow-up source audit found that its `CONFIRM` branch can activate a linked accepted-offer employee without enforcing the approved onboarding checklist, synchronizing the candidate/case, or emitting the employment ledger edge. Normal onboarding completion subsequently rejects an already-active employee. This sequence was established by source inspection, not reproduced at runtime in this checkpoint.

The next slice must recheck exact canonical linkage and the approved checklist at decision time; preserve independent organization-scoped `approvals.manage` authority without granting `employees.manage`; bind any ledger emission to that exact approved request; complete candidate/case/employee state in the outer transaction; preserve standalone confirmation outcomes; and verify rollback/idempotency. The pending approval's persisted recommendation is authoritative, because repeated submissions currently reuse its original payload. There is no historical relationship backfill in this batch.

The catalogue-only services and partial-module work remain open as listed above. In particular, no acknowledged government filing, bank settlement, provider authorization, complete statutory rule validation, knowledge base/SLA engine, production recovery certification, or universal role-content completeness is claimed. The overall development goal remains active.
