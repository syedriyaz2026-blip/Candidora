# Testing

The current local verification passes the expanded backend suite (**73 passed** on SQLite), frontend component tests (**7 passed**), strict TypeScript/build, Ruff checks, and an isolated SQLite migration drift check. The historical regression report is retained as an audit trail; its six defects have corresponding regression coverage and no longer reproduce in the current source.

Backend tests cover auth/cookies/CSRF/origin/RBAC, tenant ownership, secret masking/encryption, resume parsing and corrections, role limits, deduplication, matching uncertainty, adapter normalization, scheduler timezone/DST/idempotency, daily summaries, durable tasks, retry/dead-letter state, application evidence, SMTP authorization/ambiguity/cancellation and OAuth state/PKCE/replay/token refresh/provider receipts. Provider tests use fixtures; they do not prove a live account connection.

`pytest` defaults to a project-local SQLite test file. `scripts/test-mysql.py` derives only the isolated `jobagent_test` schema from the workspace MySQL configuration and reruns the same suite. Test collection refuses non-SQLite databases without `_test` suffix. Tests reset their schema. Do not use real customer data in that schema.

Frontend Vitest tests verify pending-action locks, accessible control labels/toggles, unknown score display and list formatting. TypeScript strict checks run as part of the build.

Playwright runs the user journey through registration, profile, resume upload/review, role creation/reload, import/match, shortlist/preparation, submission evidence, contacts, draft-only outreach and a paused schedule. It also opens all demo routes, checks dark/light themes, captures desktop/mobile screenshots and checks horizontal overflow. Browser tests never contact an employer or send an email.

Run tests from README. Chromium and temporary files are stored inside the workspace. Browser reports are in `frontend/playwright-report`; screenshots and JUnit files in `.runtime`. CI uses MySQL, Redis, Linux Celery and Docker builds. The CI definition must execute in its hosting environment before calling it verified.

First actual MySQL run caught a precision bug: default DATETIME rounded task eligibility into the future. Migration `b56e1b22a907` preserves microseconds and the same suite then passed. Browser tests caught a form hint being included in its control name; form labels now use explicit `htmlFor` and hint `aria-describedby`.

The full MySQL migration rollback also caught generated index drops that violated active foreign-key requirements. Downgrades now drop dependent tables in order, allowing MySQL to remove their indexes with them. `scripts/check-migrations.py` verifies upgrade, schema drift, full downgrade, re-upgrade and microsecond precision using only `jobagent_test`.

See Implementation.md for the final observed results and limitations. Dependency audits cover upstream packages; they do not replace application security testing.
