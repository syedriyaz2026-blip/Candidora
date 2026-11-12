# Interview retry attempts — development report

Scope: the interview retry-attempt gap only. Other contributors' shared-file changes are preserved. No commit, push, deployment, production-data migration, or external provider action was performed.

## Behavior

- An authorized company hiring reviewer or agency recruiter can authorize a distinct attempt for the latest FAILED, EXPIRED, CANCELLED, or NO_SHOW session. Candidate self-authorization, foreign tenants, unassigned panels/jobs/recruiters, revoked memberships, inactive rounds and closed applications are denied. Agency client contracts are checked where applicable.
- New attempts receive new IDs/keys, monotonically increasing attempt numbers, empty evidence/results, and fresh consent/timing. Prior sessions, answers, reports and reviews retain their IDs and contents. The actual review model is `InterviewReview` / `interview_reviews`; there is no `InterviewRoundReview` in this repository.
- Authorization records the actor, reason and predecessor session in an interview event and audit record. A panel RETRY decision waits for all configured reviewers; the existing pass rule applies, and a FAIL vote prevents the fallback retry outcome.
- Candidate history returns separate reports/feedback with `is_latest_attempt`. Historical attempts cannot be restarted, cancelled or reopened for human review after a successor exists. Company/agency projections select the latest session deterministically.
- Assessment retries require exactly the configured question count. Bank IDs and normalized prompt snapshots from earlier attempts prevent repetition, including legacy questions and replacement bank rows. Insufficient inventory returns actionable HTTP 409 and rolls back assignments, usage, consent and timing. Resume retains the assigned set. Unscripted HUMAN_INTERVIEW rounds remain exempt; initial attempts retain existing legacy/empty-bank behavior.
- Company/agency UI exposes a reason-required authorization control, disables duplicate submissions, reports server denials and labels attempt numbers. Candidate UI labels previous attempts as read only.

## Migration and concurrency

`ck12345678901` follows `cj12345678901`; the support contributor's `cl12345678901` follows `ck12345678901`. The constraint changes from unique `(application_id, round_id)` to named `uq_interview_sessions_attempt` on `(application_id, round_id, attempt)`. Existing session IDs and foreign-key references are preserved. SQLite batch reconstruction temporarily disables cascading foreign keys, checks referential integrity, and restores the prior enforcement setting.

Downgrade restores the original constraint only when each application/round has at most one stored session. It raises before changing anything when multiple attempts exist. It never deletes, merges or renumbers retry history. An operator must explicitly preserve/archive that history before a downgrade can proceed.

Retry/review requests lock the original session; retry creation also locks the application. The unique constraint is the final duplicate-attempt guard. Recognized SQLite/MySQL lock or duplicate contention returns HTTP 409 with transaction rollback. A real two-client concurrent HR test verifies one HTTP 201, one HTTP 409, one successor and one authorization event.

## Verification

Final backend gate: **71 passed, 13 existing deprecation warnings, 224.46 seconds**, after the final prompt-normalization correction. This includes 43 retry regressions, assessment/company/agency workflows, candidate journeys, migration preservation and migration-graph tests. A prior broader run including the universal-assessment catalogue passed **63 tests**; these selections overlap and are not additive. The targeted count/concurrency selection passed 5 tests, including 0/10 and 1/10 inventory rejection and 10/10 success/resume. The final legacy-pool test also verifies a non-English unused prompt is counted correctly. UI retry and company/agency component tests passed **19 tests** (11 retry-specific). TypeScript compilation, scoped Ruff and scoped diff whitespace checks passed. The slice is ready for the coordinating agent's combined migration/browser gate.

Migration tests exercise FK-enabled SQLite reconstruction, duplicate-number rejection, safe downgrade/re-upgrade and refusal of a lossy downgrade. A fresh-database test runs the full Alembic chain to `cj`, inserts actual answer/review/report ORM records, upgrades to `ck`, and verifies preserved references and successful attempt 2 insertion.

The coordinating agent owns combined MySQL migration and browser E2E gates. No MySQL concurrency or production/provider execution is claimed by this report.

Reproduce the final backend gate from `D:\JOB_AGENT`:

```powershell
$env:TEST_DATABASE_URL='sqlite:///file:interview_retry_release_gate?mode=memory&cache=shared&uri=true'
.\.venv\Scripts\python.exe -m pytest tests/test_interview_attempt_regressions.py tests/test_assessment_regressions.py tests/test_company_posting.py tests/test_marketplace.py tests/test_interview_retry_migration.py tests/test_migration_graph.py tests/test_candidate_journey_regressions.py tests/test_workflows.py -o addopts='' -q --tb=short
```

From `frontend`, the UI gate is `npm test -- src/components/InterviewRetry.test.tsx src/components/CompanyAgencyWorkflows.test.tsx`; TypeScript is `npm run typecheck`.

## Exact files owned by this slice

- `backend/interviews.py`
- `backend/assessment_engine.py`
- `backend/api/agency.py` — interview sections only
- `backend/api/company.py` — interview sections only
- `backend/api/jobs.py` — interview sections only
- `backend/models.py` — `InterviewSession` unique constraint only
- `backend/schemas.py` — `InterviewRetryInput` only
- `database/migrations/versions/ck12345678901_interview_retry_attempts.py`
- `frontend/src/components/InterviewRetry.tsx`
- `frontend/src/components/InterviewRetry.test.tsx`
- `frontend/src/pages/Agency.tsx` — interview controls only
- `frontend/src/pages/Company.tsx` — interview controls only
- `frontend/src/pages/Jobs.tsx` — interview attempt labels/actions only
- `tests/test_interview_attempt_regressions.py`
- `tests/test_interview_retry_migration.py`
- This report.
