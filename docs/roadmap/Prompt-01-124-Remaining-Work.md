# Prompt 01–124 Remaining Work

**Repository:** D:\\JOB_AGENT  
**Audit date:** 2 October 2026

## Executive result

The completion register contains 124 individual rows. This report prioritizes work based on evidence, not roadmap prose.

| Status | Count |
|---|---:|
| COMPLETED AND VERIFIED | 0 |
| IMPLEMENTED BUT NOT FULLY VERIFIED | 23 |
| PARTIALLY COMPLETED | 1 |
| NOT IMPLEMENTED | 0 |
| BLOCKED | 0 |
| INSUFFICIENT EVIDENCE | 100 |

A zero count for NOT IMPLEMENTED does not mean all features exist; most unavailable original definitions are classified INSUFFICIENT EVIDENCE as required. No prompt is marked completed solely because a page, route, report, or consolidated prompt exists.

## P0 — migration and data integrity

### 1. Resolve Alembic model/migration drift

The guarded scripts/check-migrations.py run against isolated jobagent_test reaches head fabc45678901 but alembic check reports missing created_at indexes across agency, interview, notification, resume and workflow tables; nullable mismatches for application decision reason, interview report summaries and interview review feedback; and the obsolete ix_interview_rounds_job_active index.

Required action: create a reviewed migration/model alignment change, apply only to the isolated test schema first, then rerun drift verification. Do not reset jobagent.

### 2. Correct downgrade ordering

A prior full downgrade failed in fabc45678901_workflow_engine.py with MySQL error 1553 because an index required by a foreign key is dropped before the foreign key. Remove dependent foreign keys/tables in safe order, then recreate the upgrade/downgrade test.

### 3. Complete clean MySQL gate

    .venv\\Scripts\\python.exe scripts\\check-migrations.py
    .venv\\Scripts\\python.exe scripts\\test-mysql.py

Acceptance requires clean upgrade, no drift, full downgrade, re-upgrade, timestamp precision, focused MySQL tests, API startup and health. The test schema must remain isolated and disposable.

## P1 — core recruitment completeness

- Verify agency membership and recruiter authorization paths with API-level cross-tenant tests.
- Verify application duplicate/idempotency and all status transitions under concurrent requests.
- Verify configurable interview round progression, evaluation evidence and human approval.
- Define and implement offer/onboarding only if present in recoverable requirements; current source evidence is insufficient for broad offer claims.
- Verify candidate document access, interview evidence access and recruiter visibility boundaries.

## P2 — integrations and AI

- Configure and exercise authorized SMTP/Gmail/Outlook delivery in a non-production account.
- Keep provider acceptance distinct from delivery/open/reply confirmation.
- Add OCR/malware scanning/hostile-document isolation if required by an authoritative specification.
- Keep deterministic matching explanations and human review; do not claim semantic/LLM matching is active.
- Verify background Redis/Celery transport separately from the validated local database worker.

## P3 — operations and release

- Provision isolated infrastructure for Docker/Redis/Celery and migration recovery drills.
- Verify backup/restore and retention procedures.
- Run hosted CI in its actual provider environment.
- Add production ingress controls, secret rotation, TLS/domain configuration, monitoring, alerting and rollback rehearsal.
- Produce a release decision only after evidence exists.

## Prompt definition recovery

Original prompt definitions for 01–60 and the original source definitions for most prompts 61–124 were not found in the repository. The completion register records those rows as INSUFFICIENT EVIDENCE, not completed. To audit them accurately, preserve canonical prompt files in repository documentation or provide them as auditable input.

## Verified current baseline

- Backend full suite: 85 passed.
- Focused backend suite: 39 passed.
- Frontend tests: 7 passed.
- Frontend production build: passed.
- Ruff: passed.
- Browser suite: 6 passed.
- Local application MySQL startup/migration and API health: passed.
- Clean migration gate: not passed because drift and downgrade defects remain.
- Live provider delivery, Docker/Redis/Celery, cloud deployment, backup restoration and production infrastructure: unverified.

## Single highest-priority next action

Fix the migration/model drift and workflow downgrade ordering, then rerun the isolated jobagent_test migration gate and focused MySQL tests without touching the application database.

