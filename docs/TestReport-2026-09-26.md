# Historical regression report — 26 September 2026

> Status note: this report records the defects found on 26 September. The current source includes fixes and regression coverage for all six listed defects; local verification on 30 September reports 72 backend tests and 7 frontend component tests passing. Keep the detailed findings below as historical evidence, not as the current verdict.

## Verdict

**Historical snapshot: six reproducible defects were found.** Those defects were subsequently fixed and covered by regression tests. The original results below are preserved for traceability.

All development/test artifacts stayed under `D:\JOB_AGENT`. No real emails or applications were sent. No other projects, agents, global services or Docker installation were changed.

## Results

| Check | Observed result |
| --- | --- |
| Expanded backend suite, SQLite | **66 passed, 5 failed**, 71 collected; 232.7 seconds |
| Same expanded suite, MySQL 8.4.10 | **66 passed, 5 failed**, 71 collected; 398.8 seconds |
| Frontend component tests | **5 passed** |
| Expanded browser workflows | **5 passed, 1 failed**, all 6 executed; 2.5 minutes; follow-up timezone assertion fails |
| Strict TypeScript / production frontend build | Passed |
| Python lint and formatting | Passed |
| MySQL migrations | Upgrade, drift check, full downgrade, re-upgrade and microsecond-precision check passed on `jobagent_test` |
| OpenAPI artifact | Matches the current application's generated schema |
| Python dependency audit | 89 distribution entries checked; zero known vulnerabilities; the local `job-agent` package has no registry advisory entry and was unscanned |
| Production npm dependency audit | Zero known vulnerabilities |
| Live Greenhouse discovery | 158 public records returned; all passed normalized input validation |
| Live Lever discovery | 321 public records returned; all passed normalized input validation |
| Docker Compose configuration | Passed validation |
| Docker engine / container execution | Blocked: Docker daemon pipe unavailable |

Coverage for `backend`, `workers`, and `scheduler`: **83.5% statements, 65.5% branches, 80.4% combined**. The baseline combined coverage was approximately 68%. Coverage includes failing tests and excludes the standalone `scripts` directory; it does not imply correctness or comprehensive security coverage. Seed/bootstrap/export CLI paths and some worker/process-lifecycle branches remain uncovered by the automated Python suite.

Both backend runs emit one upstream Starlette/httpx deprecation warning. This is separate from the five actual assertion failures.

Final live health check: API, MySQL, worker and scheduler are **UP**; Redis is **UNAVAILABLE** and email is **NOT_CONFIGURED**. The portal remains running in its existing Windows database-polling mode. The original `.env` and demo credential file timestamps are unchanged.

## Defects

### QA-01 — API size guard is bypassed by chunked requests

Priority: high before exposing the API publicly.

- Location: `backend/main.py:40`.
- Reproduction: `test_request_size_limits_cover_chunked_requests` in `tests/test_extended_api.py`.
- The test sets the upload limit to 1 MiB, making the middleware request limit 2 MiB. A JSON body over that limit returns 413 with Content-Length. The same body streamed without Content-Length reaches schema validation and returns 422.
- Cause: middleware checks only the declared Content-Length, not accumulated received bytes.
- Impact: the application's own request-size protection is ineffective for chunked input, creating an unbounded parsing/memory risk if the API is directly exposed. The supplied Nginx configuration has a separate ingress limit, but its container runtime was not tested.
- Suggested fix: enforce a receive-stream byte limit in addition to the early header check; keep an ingress limit as defense in depth.

### QA-02 — Null resume corrections return HTTP 500

Priority: medium.

- Location: `backend/api/resources.py:103`; nullable `ResumeUpdate.parsed` in `backend/schemas.py`.
- Reproduction: upload a valid resume, then PATCH `/api/resumes/{id}` with `{"parsed": null}`.
- Expected: a defined no-op/clear behavior or a safe 422 validation response. Actual: 500 caused by `set(None)`.
- Regression: `test_null_resume_correction_never_causes_server_error`.
- Suggested fix: reject null or handle it before iterating the correction fields.

### QA-03 — Resume correction fields accept invalid structured values

Priority: medium.

- Location: `backend/api/resources.py:112` and `ResumeUpdate.parsed` in `backend/schemas.py`.
- Reproduction: PATCH a resume with `{"parsed":{"summary":{"unexpected":"object"}}}`.
- Expected: 422 for a non-text summary. Actual: 200 and the invalid object is stored.
- Regression: `test_resume_structured_fields_are_typed`.
- Cause: correction keys are allowlisted, but only skills and experience receive value-type checks.
- Suggested fix: a typed correction schema covering every permitted field, plus length/list limits.

### QA-04 — Worker can overwrite a cancellation after task claim

Priority: high for reliable cancellation.

- Location: `workers/runner.py:37`.
- Reproduction: `test_cancellation_between_task_claim_and_discovery_is_preserved` deterministically inserts cancellation at the boundary after a task is claimed but before discovery starts.
- Expected: run remains CANCELLED. Actual: discovery resets it to RUNNING and ultimately ACTION_REQUIRED for the no-source fixture, while the task remains cancelled.
- Confirmed independently on SQLite and MySQL.
- Suggested fix: recheck task/run cancellation before discovery begins and use guarded state transitions. The existing queued-task cancellation test still passes; this is a different timing window.

### QA-05 — OAuth callback without a code reports connected

Priority: medium; misleading success state, not a demonstrated authorization bypass.

- Location: `backend/oauth.py:142` and `backend/oauth.py:145`.
- Reproduction: begin a valid OAuth flow, then call its callback with valid state/browser cookie but neither code nor error.
- Expected: failure/denial response. Actual: redirect to `/connections?oauth=connected`, without a token exchange or stored connection.
- Regression: `test_oauth_missing_code_does_not_report_connected`.
- Suggested fix: treat missing code as failure and set connected only after successful exchange and persistence.

### QA-06 — Contact follow-up editor loses the local timezone

Priority: medium; visible data-editing defect.

- Location: `frontend/src/pages/Outreach.tsx:132`.
- Reproduction: browser timezone Asia/Kolkata; create a contact with follow-up `2030-06-01 09:30`, then reopen Edit.
- Expected input: `2030-06-01T09:30`. Actual input: `2030-06-01T04:00`.
- Cause: the editor slices the UTC timestamp directly into a `datetime-local` value. Saving this value again would interpret it as local time.
- Regression: `contact text is escaped and follow-up editing preserves local time` in `frontend/e2e/extended.spec.ts`. The escaped-text/XSS assertions in that test pass before the timezone assertion fails.
- Suggested fix: convert the stored UTC instant into local date/time components before populating the control; keep serialization back to UTC on save.

## Passing coverage added in this pass

- Anonymous access rejection across private API groups; duplicate registration; account-creation switch; signup privilege injection rejection; login cookie flags and session revocation.
- Cross-account CRUD isolation for contacts, templates and answers; foreign resume download and job/application reference rejection.
- Real in-memory DOCX and text-bearing PDF parsing; resume default/archive rules; nonnumeric/out-of-range experience rejection.
- Job search, SQL-like input handling, literal wildcard search, filtering, pagination and ignore behavior.
- Application deduplication, recording quotas, evidence and post-submission preparation protection.
- Schedule update idempotency, queued cancellation/retry, role deletion and pending-task cancellation.
- Draft edit/schedule/cancel without real transport; provider disconnect; notification read state; persisted preferences; dashboard range validation; admin authorization; daily summary.
- Password-confirmed account deletion, owned-row/file cleanup, and preservation of another account.
- Production configuration guards; auth throttling; sanitized adapter failures; SMTP TLS/authentication fixtures; durable outbox broker failure/duplicate dispatch; expired worker leases; disabled roles.
- Outlook PKCE callback and send-acceptance fixtures; expired OAuth state, revoked initiating sessions and missing refresh-token handling.
- Browser template/answer CRUD, matching preference validation/persistence, summary preference persistence, export, role draft settings, and escaped contact text.

The original candidate workflow and demo route/theme/mobile tests also run. Browser tests use synthetic data only. The extended browser suite deletes its own disposable account and associated synthetic records after completion, including when its final assertion fails. Demo and pre-existing user accounts are preserved.

## Blocked or not proven

- Docker images, the containerized stack and Redis/Celery broker transport could not be exercised because the Docker daemon is unavailable. Mocked dispatch failure tests do not establish real broker connectivity.
- Live Gmail/Outlook authorization and SMTP/provider delivery need operator credentials and explicit authorization. Only fixture transports were used. No real message was sent.
- Automatic application submission is not implemented by the current adapters; manual fallback was tested. No platform credentials, CAPTCHA/MFA bypass or employer submission was attempted.
- Hosted CI, cloud deployment, load/soak testing, recovery/backup drills, full accessibility auditing and independent penetration testing are not verified by this pass.
- “Zero known dependency vulnerabilities” is not a statement that application code is vulnerability-free; QA-01 remains open.

## Evidence and reproduction

- SQLite JUnit: `.runtime/full-test-sqlite.xml`.
- MySQL JUnit: `.runtime/mysql-test-results.xml`.
- Backend coverage: `.runtime/coverage/index.html` and `.runtime/full-test-coverage.json`.
- Browser JUnit: `.runtime/full-browser-results.xml`; HTML report: `frontend/playwright-report/index.html`; failure traces/screenshots: `frontend/test-results`.
- Python advisory report: `.runtime/python-audit-full.json`.
- Added backend tests: `tests/test_extended_api.py`, `tests/test_extended_engines.py`.
- Added browser tests: `frontend/e2e/extended.spec.ts`.

From the workspace root:

```powershell
$env:TEMP='D:\JOB_AGENT\.runtime\tmp'
$env:TMP=$env:TEMP
.venv\Scripts\python.exe -m pytest
.venv\Scripts\python.exe scripts\test-mysql.py
.venv\Scripts\python.exe scripts\check-migrations.py
Set-Location frontend
$env:npm_config_cache='D:\JOB_AGENT\.cache\npm'
$env:PLAYWRIGHT_BROWSERS_PATH='D:\JOB_AGENT\.cache\playwright'
npm test
npm run build
npx playwright test
```

Do not run MySQL schema tests and migration rollback tests simultaneously: both intentionally reset only `jobagent_test`. The live `jobagent` database is not reset. The test failures above are deliberately retained to demonstrate the defects until a separately authorized fix is applied.
