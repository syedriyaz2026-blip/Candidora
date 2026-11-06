# End-to-end improvement plan — 2026-11-04

## Scope and evidence rules

Examine the current React/TypeScript frontend, FastAPI backend, recruitment and HR domains, database migrations, background execution, deployment configuration, and dependencies. Preserve existing business behavior unless a demonstrated defect requires correction. Historical reports are context, not evidence that the present checkout passes.

Use isolated local test data. Do not send real outreach, submit real applications, charge accounts, or deploy. A provider integration is not verified merely because a mocked test passes. Production readiness requires the operational checks below as well as passing source checks.

## Phased execution and measurable gates

| Phase | Work | Completion criteria |
| --- | --- | --- |
| 1. Inventory and baseline | Map modules, routes, domains, dependencies, startup and existing tests; install locked dependencies; run baseline checks. | Frontend and backend scope assigned; clean-worktree baseline recorded; baseline test/build/lint results captured; runnable isolated environment or exact blockers recorded. |
| 2. Correctness and security | Review authentication, tenant boundaries, recruitment, HR, payroll, APIs, persistence, workers, and failure paths; fix reproduced defects. | Each confirmed high-impact issue has a fix and regression test or an explicit outstanding blocker; no known introduced contract/data-loss regressions; all backend tests pass. |
| 3. UI and integration | Verify navigation, forms, loading/error/retry behavior, access control presentation, responsive layout, and API contracts. | TypeScript and production build pass; frontend component tests pass; corrected UI behavior has targeted evidence; critical browser workflows pass at desktop and mobile widths. |
| 4. Reliability and release checks | Run full regression suites, browser workflows, isolated migration upgrade/drift/downgrade checks, dependency audits, and feasible runtime checks. | No failing required local checks remain unexplained; every new behavior-changing fix has relevant verification; migration and dependency outcomes are recorded; service/provider limitations are explicitly distinguished from passes. |
| 5. Reconcile and hand off | Review combined changes, update findings and acceptance ledger, document operations and unresolved requirements. | Every finding has severity, disposition, evidence and next step; reproducible commands and final results recorded; production readiness is only claimed if all release gates are met. |

## Critical workflow acceptance matrix

| Workflow | Required evidence |
| --- | --- |
| Register, sign in/out, session expiry/revocation | API regressions, real browser authentication; unauthorized requests rejected. |
| Candidate profile, resume, role, discovery, matching and application | Existing backend suite plus browser happy path, validation and error states; no invented external submission. |
| Agency/company recruitment and applicant review | Tenant/role checks and lifecycle regressions; matching/job visibility contracts remain consistent. |
| HR employee lifecycle, leave, attendance, payroll and forms | Existing domain/API suites plus targeted regressions for confirmed state/authorization defects. |
| Employee self-service | API contract inspection, frontend interaction verification, employee scope checks. |
| Outreach, notifications, scheduler and worker | Safe local/mocked tests, retry/idempotency checks; real provider delivery separately marked pending unless explicitly configured and tested. |
| Database and deployment | Isolated schema migrations, drift check, startup/health verification and CI configuration review; MySQL/Redis/container checks distinguished from SQLite fallback. |
| Accessibility and responsiveness | Keyboard/focus/form/error checks and browser viewport tests; no blanket WCAG claim without a complete audit. |

## Initial baseline

- Checkout: `D:\riyaz\Candidora`, branch `main`, initially clean working tree.
- Stack: React 19, TypeScript, Vite, FastAPI, SQLAlchemy, Alembic, MySQL/SQLite, Celery/Redis.
- Current implementation includes recruitment, HR, payroll, statutory configuration, workforce monitoring, billing and employee self-service.
- Existing documentation contains stale machine paths, port assumptions, and unexecuted verification claims; these must be reconciled with current results.
- Six parallel review tracks: recruitment backend, HR backend, shared/candidate frontend, HR frontend, security/authentication, and infrastructure. Root coordinates integrated verification and browser tests.

## Evidence and issue records

Each review track records its findings, changed behavior, tests and remaining limitations in this directory. The final verification record consolidates current outcomes and remaining release blockers.

## Status — 2026-11-06

The user selected finishing local source checks while keeping infrastructure gates pending. [Current verification and the requirement-by-requirement audit](2026-11-04-verification.md) record the evidence and limits.

| Phase | Result |
| --- | --- |
| 1. Inventory and baseline | Complete. Baseline failures reproduced and scope recorded. |
| 2. Correctness and security | Confirmed local defects corrected; complete backend run: 308 passes, zero failures/errors/skips. |
| 3. UI and integration | 26 component tests and strict production build pass; nine browser scenarios verified across the broad run and corrected recruitment rerun; desktop/mobile/employer screenshots inspected. |
| 4. Reliability and release checks | Local lint, formatting, audits, schema drift and configuration checks pass. MySQL, Redis/Celery, built deployment, live providers, recovery and production performance remain pending. |
| 5. Reconcile and hand off | Local handoff complete. Track findings, verification commands, measured results, architectural follow-ups and release criteria are recorded; production readiness is not asserted. |
