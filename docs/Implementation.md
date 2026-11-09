# Implementation ledger

All development, dependencies, services, and test artifacts stay beneath the repository root.
The supplied master brief is the acceptance baseline. External credentials and platform permissions are deployment inputs, not seeded integrations.

> **Historical ledger:** Counts, migration heads, runtime checks, and findings below describe the dated checkpoint in their section. They are retained as an audit trail, not as present-tense evidence for the current checkout. The [November 2026 integrated verification record](analysis/2026-11-04-verification.md) records current unresolved release gates and will contain the aggregate results after the final run settles. In particular, historical MySQL or browser runs do not verify the current migration head or replace fresh MySQL, Redis/Celery, container, hosted-CI, provider, restore, and production-operation evidence.

## Architecture decisions

- React + TypeScript SPA; FastAPI REST; SQLAlchemy + Alembic; MySQL 8.4.
- Separate Celery worker and scheduler services, Redis broker, database outbox for recoverable dispatch.
- SQLite is an explicit local/test fallback, never production or evidence of a MySQL runtime check.
- Session JWTs in HTTP-only cookies, CSRF tokens, Argon2 passwords, encrypted connection secrets and resume files.
- Public Greenhouse/Lever discovery. Restricted sources use manual import and outbound application links.
- Explainable configurable matching estimates. No claim of objective hiring probability.
- Outbound email requires an authorized message, a consented business contact and a configured SMTP/Gmail/Outlook connection. Role automation can prepare drafts but cannot authorize them.

## Implemented workflows

The local UI is backed by persistent API operations, not frontend mock responses:

- Registration/login, profile editing, session management, user isolation, admin views, export and password-confirmed account deletion.
- Encrypted PDF/DOCX/TXT upload, heuristic parsing, extraction review, resume selection/default/archive/delete and version metadata.
- Independent roles with search/filter/matching/application limits, selected sources/resume and outreach settings.
- Public board discovery, manual import, normalization, cross-source deduplication, explainable weighted estimates, shortlist and application preparation.
- Evidence-required user-reported application outcomes and traceable status history. Unsupported submission never returns success.
- Answer bank, contact provenance, conservative public hiring-mailbox suggestions, templates, opt-in role-linked draft generation, previews and explicit send/schedule/cancel controls.
- SMTP and Gmail/Outlook OAuth code paths, encrypted credentials/tokens, PKCE/state/replay protection, token refresh and provider acceptance records. Uncertain sending requires human verification.
- Timezone-aware role schedules, separate worker/scheduler processes, durable task outbox, bounded retries/dead letters, cancellation, notifications and daily UTC summary notifications.
- Dashboard charts, companies, run history, audit records, admin records, health checks, responsive light/dark UI, OpenAPI, migrations, seed fixtures, Docker and CI definitions.

## Initial implementation verification — 26 September 2026

- Actual runtime: local MySQL **8.4.10**, 31 tables including Alembic's version table; API, worker and scheduler health **UP**.
- MySQL migration upgrade → drift check → full downgrade → re-upgrade → drift check passed, including DATETIME(6) precision verification. Only the isolated `jobagent_test` schema was reset.
- Frontend: strict TypeScript and optimized Vite build passed; **5 component tests passed**.
- Browser: **2 end-to-end tests passed**, covering the candidate workflow and seeded all-route/light/dark/mobile workflow, including dark-mode color assertions. Screenshots are in `.runtime/screenshots`, reports in `frontend/playwright-report`.
- Backend: **44 tests passed on SQLite and the same 44 passed on MySQL**. Coverage includes auth, ownership, parsing, matching, quotas, workers, schedules, opt-in discovery drafts, email consent/cancellation, ambiguous acceptance and OAuth fixtures. Both runs reported one upstream Starlette/httpx deprecation warning, not a test failure. JUnit reports: `.runtime/test-results/backend-sqlite-final.xml` and `.runtime/mysql-test-results.xml`.
- Ruff lint/format checks passed. Python dependency audit and production npm audit reported no known vulnerabilities at the time checked; this is not a security certification.
- A read-only live Greenhouse public-board smoke test returned and normalized **158 jobs**. Lever normalization and both providers' error handling were fixture-tested; no claim of a live Lever account connection.
- Docker Compose configuration validation passed. Docker engine was unavailable: container image builds, the containerized stack, Redis/Celery broker transport and hosted GitHub Actions remain **unverified**. The running Windows worker uses direct database polling.

Regression testing found and fixed MySQL timestamp rounding, foreign-key-backed index rollback ordering, accessible form-label ambiguity, stale email-send/cancel races, normalized company deduplication, missing role-to-outreach draft wiring and dark-theme contrast. Browser assertions now check dark background/heading colors as well as functionality; the all-route test has a separate two-minute budget for navigation and browser teardown.

## Explicit limits and acceptance gaps

This is a working local end-to-end implementation, **not a claim that every production requirement in the master brief is complete**.

1. No application-submission adapter is enabled. Greenhouse/Lever provide discovery; LinkedIn, Naukri and other unsupported portals remain MANUAL. There is no CAPTCHA/MFA/anti-bot bypass.
2. Matching and resume extraction are deterministic heuristics, not a configured LLM/semantic service. Local malware scanning/quarantine gates are implemented for supported upload paths; OCR and isolated hostile-document processing are not implemented.
3. Live SMTP/Gmail/Outlook delivery needs your provider configuration and account consent. OAuth and send behavior are fixture-tested, not live-account verified. Provider acceptance is not delivery/open/reply tracking.
4. Discovery drafts use an existing saved contact at the same company and one selected template. Broader contact enrichment, automated follow-up sequences and summary emails are not implemented. Contact follow-up dates can be stored; messages can be individually scheduled.
5. Structured skills/profile/configuration data uses validated JSON alongside relational ownership tables; there is no normalized enterprise skills taxonomy.
6. Password recovery/address verification, MFA/SSO, secret-rotation tooling, managed backups/restore drills, distributed ingress limits, load testing and independent security review remain production work. See Security.md.
7. No cloud target, domain, registry or deployment credentials were supplied. Deployment documentation and an environment-gated CI handoff exist; no cloud release was performed.

## Safe local handoff

Open `http://localhost:28778`. Register your own account or use the generated credentials in `.runtime/demo-login.txt`. Demo records are clearly illustrative, schedules are paused and contacts are not authorized for outreach. No real employer application or email was sent during development/testing.

`scripts/start-local.ps1` restarts the already-initialized workspace MySQL when needed and starts this project's local services. It refuses occupied API/UI ports and does not terminate other applications' processes. Logs, dependencies, caches, portable database, encrypted uploads and browser artifacts remain beneath the repository root. Provider setup is documented in EmailOAuth.md and Configuration.md.

## Gap-closure execution — 2 October 2026

The first verified P0 gap was local MySQL startup failure during migration `8b3c4d5e6f70_recruitment_posting_fields`: MySQL rejects server defaults on `TEXT` columns. The migration now adds the text fields as nullable, backfills existing rows, and then enforces non-nullability. The same MySQL-safe definition was applied to the later `application_decisions` and `interview_reports`/`interview_reviews` migrations. Existing local records were preserved; only empty, partially committed columns from the failed local migration attempt were repaired before rerunning the migration chain.

The development-only demo seed was also corrected so `demo@example.com` is a candidate workspace rather than an administrative account, matching the seeded candidate data and browser acceptance flow. Vite now ignores generated Playwright reports and test results so its development watcher does not crash when browser traces are rewritten.

Verified results:

- Local portable MySQL migration upgrade and `scripts/start-local.ps1 -Seed`: passed; API, worker, scheduler, and frontend started.
- API health `GET /api/health`: `{"status":"ok","api":"UP"}`.
- Focused backend tests: 39 passed, 1 upstream Starlette/httpx deprecation warning.
- Full backend suite immediately before this gap closure: 85 passed, 1 upstream Starlette/httpx deprecation warning.
- Frontend component tests: 7 passed.
- Frontend production build and strict TypeScript build: passed.
- Ruff checks for backend, workers, scheduler, and tests: passed.
- Candidate browser workflow: passed.
- Demo dashboard/navigation/dark-mode/mobile browser workflow: passed after the fixture correction.
- Complete browser suite after the fixes: 6 passed in 1.2 minutes.

Remaining verification gaps at that earlier checkpoint: the configured `jobagent` MySQL user could not create a separate disposable schema (`1044 Access denied`), so migration-from-zero verification required a database administrator or a separately provisioned test schema. Docker/Redis-Celery transport, live provider delivery, and production infrastructure verification also remain outstanding. The platform is not being marked production-ready based on this milestone alone.

## Clean MySQL migration verification — 2 October 2026

The repository configuration and procedures were inspected without modifying the live `jobagent` schema. Alembic loads `DATABASE_URL` from `.env` through `database/migrations/env.py`; the migration chain has head `fabc45678901`. The documented disposable target is `jobagent_test`, and `scripts/test-mysql.py`/`scripts/check-migrations.py` deliberately restrict destructive operations to that test schema.

The read-only MySQL permission check confirmed:

- The application connection is using `jobagent` on MySQL `8.4.10`.
- The separate `jobagent_test` schema exists and is not the application schema.
- The configured test principal has `ALL PRIVILEGES` on `jobagent_test.*` and does not have server-wide privileges to create or drop databases.
- The live application schema remained at Alembic head and was not reset.

Required administrator privileges for a clean disposable run are either:

- provision a disposable `jobagent_test` schema and grant the configured migration/test principal full DDL/DML access on `jobagent_test.*`, including `CREATE`, `ALTER`, `DROP`, `INDEX`, `REFERENCES`, and `CREATE/DROP` for tables and the Alembic version table; or
- provide a separately provisioned MySQL test connection equivalent to the CI configuration, where the test principal has full privileges on its isolated database.

The application runtime principal must not be granted privileges on unrelated schemas. Production migration privileges should remain a separate, controlled release-job principal as documented in `docs/Deployment.md`.

The existing isolated schema was reset only through the repository's documented test procedure. No production or application records were involved. The clean-upgrade verification used the equivalent guarded procedure below:

```powershell
.venv\Scripts\python.exe scripts\ensure-local-mysql.py
.venv\Scripts\python.exe scripts\check-migrations.py
```

For direct evidence, the isolated schema was reduced to zero tables, then upgraded to head:

```text
TABLES_BEFORE_UPGRADE=0
CLEAN_UPGRADE=PASS
ALEMBIC_HEAD=fabc45678901
TABLES_AFTER_UPGRADE=43
NON_PRIMARY_INDEXES=148
```

The API remained available after the verification:

```text
GET http://127.0.0.1:8177/api/health -> 200 {"status":"ok","api":"UP"}
GET http://127.0.0.1:8177/api/system-health -> 401 Unauthorized without an authenticated user (protected endpoint)
```

Focused backend verification after the migration run passed:

```powershell
.venv\Scripts\pytest.exe tests\test_workflows.py tests\test_extended_engines.py -q --junitxml=.runtime\migration-focused-backend.xml
```

Result: **11 passed**, with one existing Starlette/httpx deprecation warning and no test failures. The development seed behavior was inspected but not executed against this schema because it writes generated local demo credentials and files; its source explicitly disables seeding in production and preserves an existing demo account.

The complete migration gate is **PASS WITH BLOCKERS**, not a clean pass:

1. `scripts\check-migrations.py` reached the upgrade head but `alembic check` reported model/migration drift. The confirmed differences include missing `created_at` indexes for several tables, nullable/default mismatches on `application_decisions.reason`, `interview_reports.objective_summary`, `interview_reports.ai_summary`, and `interview_reviews.feedback`, plus the obsolete `ix_interview_rounds_job_active` index.
2. A full downgrade from head failed in `fabc45678901_workflow_engine.py` with MySQL error 1553 because the downgrade attempts to drop `ix_workflow_executions_workflow_id` before removing the foreign key that requires that index. This is a confirmed rollback defect, not a permission failure.
3. The isolated `jobagent_test` schema was restored to Alembic head after the failed rollback inspection. The live `jobagent` schema was never reset or used as a disposable target.

No password was requested, printed, or exposed. The highest-priority next action is to add a reviewed migration/model-alignment fix and correct the workflow downgrade ordering, then rerun the guarded upgrade, drift, full downgrade, and re-upgrade sequence on an administrator-provisioned disposable schema. Until that rerun passes, clean MySQL migration readiness remains blocked.

### Prompt 125 rerun — 2 October 2026

The guarded command was rerun against the isolated `jobagent_test` schema:

```powershell
.venv\Scripts\python.exe scripts\ensure-local-mysql.py
.venv\Scripts\python.exe scripts\check-migrations.py
```

`ensure-local-mysql.py` passed. The upgrade phase completed to head, but `alembic check` failed with `AutogenerateDiffsDetected`; the schema was not treated as a clean migration pass. Current drift reported by Alembic includes missing `created_at` indexes on agencies, agency members, application decisions, interview events, interview reports, interview reviews, interview rounds, interview sessions, notification deliveries, resume parse attempts, workflow definitions and workflow executions; nullable mismatches for `application_decisions.reason`, `interview_reports.objective_summary`, `interview_reports.ai_summary` and `interview_reviews.feedback`; and removal of obsolete `ix_interview_rounds_job_active`. Because the guarded script stops at drift detection, no downgrade was attempted in this rerun. The live `jobagent` schema was not used or reset.
