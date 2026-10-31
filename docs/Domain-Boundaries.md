# Domain Boundaries

This document defines the intended boundaries for the combined Candidora platform. It is a refactoring contract: behavior and database compatibility take priority over moving files.

## Domain map

```text
platform
├── identity       users, sessions, authentication, MFA, RBAC
├── tenancy        organizations, agency membership, ownership, scopes
├── operations     tasks, runs, schedules, notifications, audit, health
├── governance     privacy, consent, retention, legal holds, webhooks
└── commercial     plans, subscriptions, invoices, usage, branding

recruiting
├── candidate      profiles, resumes, roles, sources, matching
├── discovery      companies, jobs, job sources, deduplication
├── hiring         applications, interviews, offers, decisions
├── agency         agency jobs, pipelines, stages, candidate review
└── outreach       contacts, templates, drafts, delivery

hr
├── organization   units, positions, employees, reporting lines
├── lifecycle      onboarding, documents, compliance, exit
├── attendance     leave, attendance, workforce policy and sessions
├── compensation   salary structures, payroll runs and entries
└── performance    cycles, reviews, approvals

statutory
├── calculations   HRA, PF contribution, PF row validation, totals, challans
├── compliance     statutory configurations, holidays, employee statutory profiles
├── batch-lifecycle PF upload, working generation, challan readiness
└── credentials    encrypted portal credentials and organization scope
```

## Ownership rules

1. API routers validate transport data and resolve dependencies. They should not become the source of reusable business rules.
2. Each domain owns its workflows and status transitions. Cross-domain behavior must enter through a service or event contract.
3. `identity`, `tenancy`, `operations`, `governance`, and `commercial` are shared platform capabilities. Recruiting and HR may depend on them; platform modules must not depend on recruiting or HR.
4. Recruiting and HR may share stable identifiers and integration concepts, but should not import each other's API routers or presentation helpers.
5. Persistence models are shared infrastructure. A model may reference another domain when the relationship is part of the product contract, but query and mutation logic belongs to the owning domain.
6. Frontend pages compose journeys. Reusable controls and domain-specific data hooks belong in components or domain modules, not in the application shell.
7. External side effects (email, job-board calls, calendar sync, storage, payment providers) belong behind adapters/services and must not be called directly from frontend-facing route logic.

## Dependency direction

Allowed direction:

```text
frontend shell/pages
        -> API contracts
        -> domain services
        -> shared platform services
        -> persistence/adapters
```

Domain-to-domain calls should be explicit and narrow:

```text
recruiting -> platform
hr         -> platform
recruiting <-> hr only through approved contracts/events
platform   -X-> recruiting or hr
```

The following are architectural violations to remove or prevent:

- An API module importing another API module for reusable business logic.
- Company or agency presentation helpers being used by candidate job routes.
- HR routes directly mutating recruiting state without a named hiring/employee transition service.
- Recruiting routes directly mutating payroll, leave, attendance, or workforce-monitoring state.
- Frontend role checks being treated as a replacement for backend authorization.

## Current coupling inventory

These are known seams in the current implementation and are intentionally recorded before refactoring:

| Current seam | Risk | Intended direction |
| --- | --- | --- |
| `backend.api.jobs` imports `backend.api.agency.agency_job_view` | API-layer coupling and duplicated view ownership | Move shared job projection to a neutral recruiting presentation/service module |
| `backend.api.company` imports helpers from `backend.api.agency` | Company behavior depends on agency transport code | Move URL normalization and job input mapping to recruiting/domain helpers |
| `backend.api.operations` imports agency dashboard logic | Operations becomes a cross-domain composition point | Use an explicit dashboard/query service with domain-owned projections |
| `backend.models` contains all domains in one module | High merge risk and unclear ownership | Split models by domain gradually while preserving table names and imports |
| `backend.api.people` contains most HR workflows | Large change surface and difficult testing | Extract HR services by lifecycle, attendance, compensation, and performance |
| `frontend/src/pages/Operations.tsx` mixes operations/admin/system views | Navigation and permission complexity | Split screens by user journey after backend contracts stabilize |
| `backend/api/people.py` now contains onboarding, benefits, salary history, advances, adjustments, leave, payroll, statutory profiles, attendance, performance, exit, and documents | Very large HR transport surface and high regression risk | Extract one capability family at a time behind domain services; keep organization checks at the boundary |
| `backend/api/statutory.py` mixes pure calculations, PF batch lifecycle, credentials, holidays, and configuration | Compliance arithmetic can become coupled to persistence and secrets | Keep calculations in `statutory_service.py`; split persistence workflows separately |
| `frontend/src/pages/HR.tsx` owns HR navigation, queries, mutations, and multiple inline workflows | Large render surface and shared refresh-state coupling | Extract complete tab sections only when their query/mutation contract is explicit |

## Refactoring sequence

The safe order is:

1. Add characterization and boundary tests around the current behavior.
2. Extract neutral, domain-owned helpers from API-to-API imports without changing endpoints.
3. Introduce explicit service interfaces for cross-domain transitions.
4. Split oversized backend modules one capability family at a time.
5. Split frontend pages along the same capability boundaries.
6. Split model files only after import paths and migration behavior are covered.
7. Verify SQLite and MySQL migration paths, tenant isolation, permissions, and end-to-end workflows.

Statutory compliance follows an additional rule: calculation output must remain usable without a database or authenticated request context, while credential and batch lifecycle operations must remain organization-scoped and audited.

No table should be renamed, dropped, or re-keyed as part of a structural refactor unless a separate migration plan and rollback path exist.
