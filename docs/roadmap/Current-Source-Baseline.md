# Current Source Baseline

**Snapshot date:** 2026-10-04  
**Repository:** `D:\JOB_AGENT`  
**Audit scope:** Prompt 125 read-only reconciliation of the current working tree.

## Repository and verification context

This directory is not a Git checkout (`git status` and `git rev-parse` both report that no repository was found), so there is no commit or Git worktree baseline available. The audit therefore uses the files currently present under `D:\JOB_AGENT`. The source archive supplied for context was reconciled against the current files rather than treated as authoritative.

The application is a React/TypeScript frontend with a FastAPI and SQLAlchemy backend, Alembic migrations, MySQL/SQLite configuration, a local polling worker and scheduler, and Docker/Celery/Redis production definitions. The local application was running during the audit on ports 5177, 8177, and 13367.

## Actual migration state

The migration graph is linear and the actual current Alembic head is:

```text
i12345678901 (head)
  h12345678901
    g12345678901
      c1d2e3f4a567
        fabc45678901
          e9ab3c456789
            d8fa2b345678
              c7f8192a3456
                b6f708192334
                  a5e6f7081923
                    9c4d5e6f7081
                      8b3c4d5e6f70
                        7a2b3c4d5e6f
                          5f1d6c7a8b90
                            3e4527c71d2f
                              b56e1b22a907
                                4d42807b190b
                                  9d6158319d68 (base)
```

The later interview-score, offer, and recruitment-stage migrations are present. Historical reports that call `fabc45678901` the head are stale and must not be used as the current migration state.

## Verification run in this audit

| Check | Result | Evidence or limitation |
|---|---|---|
| Alembic head discovery | PASS | `.venv\Scripts\alembic.exe heads` returned `i12345678901` |
| Backend test suite | PASS | `.venv\Scripts\pytest.exe -q` completed; existing Starlette/httpx deprecation warning only |
| Frontend unit tests | PASS | `npm test -- --run`: 1 file, 7 tests passed |
| Frontend production build | PASS | `npm run build` completed successfully |
| Ruff lint | PASS | `ruff check backend workers scheduler tests scripts` reported all checks passed |
| Ruff format check | GAP | 16 existing files would be reformatted; no unrelated formatting changes made |
| Running API health | PASS | `GET http://127.0.0.1:8177/api/health` returned HTTP 200 and `{"status":"ok","api":"UP"}` |
| MySQL clean migration gate | PASS | Guarded `scripts\check-migrations.py` passed clean upgrade, drift, downgrade, re-upgrade, and DATETIME(6) precision against `jobagent_test` |
| MySQL test suite | PASS | Guarded `scripts\test-mysql.py`: 85 passed, 1 warning, 821.51 seconds against `jobagent_test` |
| Redis/Celery transport | UNVERIFIED | Local launcher uses polling mode; Docker/broker verification remains separate |
| Browser end-to-end tests | UNVERIFIED | Browser execution was not run in this read-only baseline |
| UI/UX accessibility pass | PARTIAL | Shell audit and skip-link/reduced-motion changes completed; full browser-width and screen-reader review remains |
| Live provider delivery | UNVERIFIED | No SMTP/Gmail/Outlook credentials or controlled recipient supplied |
| Production deployment, backup restore, monitoring | UNVERIFIED | No production infrastructure was supplied |

## Feature inventory

Evidence labels use **S** for source, **T** for tests present, **R** for tests run in this audit, **E** for an external environment or credential dependency, and **status** for the current assessment. A route or page alone is not treated as proof of complete behavior.

| Product area | Current source evidence | Tests present | R | E | Status |
|---|---|---:|:---:|:---:|---|
| Candidate account, profile, sessions | `backend/api/auth.py`, `backend/security.py`, profile/settings/account routes | Yes | Yes | No | Implemented; baseline tests passed |
| Resume upload, encryption, parsing, versions, review, reparse, download, delete | `backend/api/resources.py`, `backend/resume_parser.py`, `Resume*` models | Yes | Yes | Scanner/OCR optional | Implemented heuristic path; OCR and malware scanning unavailable/unconfigured |
| Role preferences and source configuration | `backend/api/resources.py`, role/source models and frontend workspace pages | Yes | Yes | Provider data optional | Implemented |
| Public discovery and manual import | `backend/adapters.py`, `backend/api/jobs.py`, source docs | Yes | Yes | Public provider availability | Implemented and bounded; live provider smoke test unrun |
| Matching | `backend/matching.py`, match provenance fields and UI | Yes | Yes | No | Implemented deterministic advisory rules engine; no LLM matching |
| Application preparation and evidence | `backend/api/jobs.py`, `Application`, `ApplicationEvent` | Yes | Yes | No | Implemented; concurrency/idempotency depth needs Prompt 128 |
| Recruiter review, stages, offers | `backend/api/agency.py`, stage/offer/decision models, migrations through `i` | Yes | Yes | Multi-tenant cases | Implemented; full authorization/concurrency audit pending |
| Agency onboarding and moderation | `backend/api/agency.py`, agency/member/job models | Yes | Yes | No | Implemented; cross-tenant and multi-membership review pending |
| Interviews and human review | `backend/interviews.py`, jobs/agency routes, rounds/sessions/reports/reviews | Yes | Yes | Browser permissions | Implemented configurable flow; evidence semantics and race cases need Prompt 129 |
| Browser media behavior | `frontend/src/interviews/browserAdapter.ts` | Partial | No | Browser APIs | Permission/readiness checks only; not recording or proctoring |
| Assessment/portfolio artifacts | No distinct authoritative requirement or artifact model found | No | No | Requirement confirmation | Requirement-gated; do not invent in Prompt 130 |
| Contact discovery and outreach drafts | `backend/outreach_drafts.py`, `backend/api/outreach.py`, contact/template models | Yes | Yes | Consent/provider | Implemented opt-in draft workflow |
| SMTP and Gmail/Outlook OAuth | `backend/emailer.py`, `backend/oauth.py`, outreach routes | Yes | Yes | Provider credentials | Code paths and fixtures exist; live delivery unverified |
| Schedules, outbox, retries, dead letters, notifications | `scheduler/`, `workers/`, operations routes and task models | Yes | Yes | Redis/Celery in production mode | Local polling path verified indirectly; real broker path unverified |
| Dashboard, exports, settings, deletion, health, admin operations | `backend/api/operations.py`, frontend pages | Yes | Yes | Admin account for positive path | Implemented; admin positive-path and deletion/retention depth pending |
| Docker, Redis/Celery, CI | `docker/`, `docker-compose.yml`, `.github/workflows/ci.yml` | CI definitions | No | Docker/GitHub | Defined but not proven by this local audit |
| Backups, restore, monitoring, rollback | Documentation and partial health/heartbeat code | Partial | No | Operational infrastructure | Unverified and incomplete as a release gate |

## Current boundaries and gaps

- The matching engine is deterministic and explainable. No external semantic or LLM provider is configured.
- Resume parsing supports the existing PDF/DOCX/TXT heuristic path. OCR, malware scanning, and isolated parser execution are not active capabilities.
- Source adapters discover public Greenhouse/Lever data and support manual imports. Restricted portals remain manual, and the source does not submit applications.
- OAuth and SMTP paths require operator-supplied provider configuration. No live message was sent during this audit.
- The local Windows launcher uses a database-polling worker. That does not prove Redis/Celery behavior.
- The demo account is a candidate account, not an administrator. Signup cannot set `is_admin`.
- The original Prompts 01–124 are unavailable, so requirements that are not recoverable from source and docs remain requirement-gated.
- Formatting is not clean under the current Ruff configuration. This is recorded as an existing quality gap and is separate from functional test results.

## Ordered next actions

1. Run Prompt 126's guarded clean MySQL upgrade, drift, downgrade, re-upgrade, and focused test gate against only `jobagent_test`.
2. Use Prompt 127 to build and test the explicit candidate/agency/manager/owner/Super Admin authorization matrix, including multiple agency memberships.
3. Verify application state transitions and concurrency/idempotency under Prompt 128.
4. Verify configurable interview progression, human review, and evidence semantics under Prompt 129.
5. Record the assessment/portfolio requirement as unconfirmed unless an authoritative requirement becomes available.
6. Continue through the remaining prompts only after each preceding evidence gap is reviewed.
