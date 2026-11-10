# CANDIDORA repository audit

**Audit date:** 2026-11-11  
**Scope:** `backend/`, `frontend/`, `database/migrations/`, `tests/`, `docs/`

## Executive result

CANDIDORA is a mature FastAPI + SQLAlchemy + Alembic + React/Vite application, not an empty scaffold. It already contains candidate, jobs, agency, company, HR, employee lifecycle, payroll, leave, attendance, statutory, messaging, notification, assessment, privacy, RBAC and workflow modules.

The primary architectural gaps against the master development prompt were not the absence of individual features. They were the absence of a shared relationship ledger for cross-module edges and a single service identity for discovery, activation, and entitlement. This audit pass adds `entity_relationships` and `/api/relationships`, plus the governed service catalogue and `/api/service-catalog`, while retaining the typed domain tables as sources of truth.

## Architecture inventory

| Area | Evidence | State |
|---|---|---|
| Frontend | `frontend/src/App.tsx`, `pages/`, `components/`, Vite, React Router | Implemented, broad workspace coverage |
| Backend transport | `backend/main.py`, `backend/api/` | Implemented, many routers; legacy surface is large |
| Domain services | `services.py`, `candidate_lifecycle.py`, `agency_operations.py`, `offer_workflow.py`, `workflow_engine.py` | Implemented in multiple bounded contexts |
| Identity/RBAC | `security.py`, `rbac.py`, `agency_access.py`, `hr_access.py` | Implemented baseline; matrix hardening ongoing |
| Database | `backend/models.py`, Alembic revisions | Broad relational schema; current head `ci12345678901` after this pass |
| Background work | `scheduler/`, `workers/`, outbox `Task` model | Implemented; broker/worker production evidence remains external |
| Testing | `tests/`, `frontend/src/*.test.*`, `frontend/e2e/` | Good regression base; backend environment-specific execution gate remains |

## Existing implemented areas

- Direct and agency job modes, agency job shares, contracts and acceptance.
- Candidate sharing consent, agency submissions, duplicate submission protection, placement and invoice records.
- Configurable job recruitment stages and interview workflows.
- Interview sessions, assessments, reviewer feedback, offers, approval chains and onboarding cases.
- Candidate-to-employee source links and employee lifecycle records.
- Organization-scoped HR data, payroll, leave, attendance, documents, statutory records and audit logging.
- Notifications, messages, privacy/retention controls, secure storage manifests and event broadcasting.

## Gaps confirmed

- Relationship semantics were spread across `Application`, `AgencyAssignment`, consent, submission and placement tables without a uniform queryable graph projection.
- Workflow definitions support bounded JSON actions, but the complete workflow-builder UX and all requested stage/task/approval entities are not yet exposed as a unified product surface.
- Company, legal-entity, staffing-provider and subsidiary concepts are partly represented by `Organization`, `Company` and flexible metadata rather than normalized first-class domains.
- Frontend portals are broad but not every prompt-listed screen has a dedicated navigation surface.
- MySQL concurrency, external providers, backup/restore, load and legal policy validation remain release gates.
- The service marketplace now has 27 seeded service identities and activation policies; feature/workflow/task/deliverable nodes are intentionally added incrementally as bounded domains reach verified acceptance.

## Current verification evidence

- Frontend unit/component suite: 30 tests passing in the existing workspace baseline.
- Alembic revision graph: linear and one head before this pass; migration check passed.
- Backend tests: use the system Python environment; the checked-in `.venv` has no pytest package. Final status is recorded in `TESTING_REPORT.md` after the focused relationship test run.
- Marketing-site production build emitted 27 service pages, one service marketplace page, 34 sitemap URLs, social cards, and service JSON-LD/canonical metadata.

## Change boundary

Existing changes in the working tree were preserved. This pass adds the relationship ledger, migration, API, authorization helper, focused regression test and documentation. It does not replace the existing typed domain models or rewrite the architecture.
