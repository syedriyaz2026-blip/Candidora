# Infrastructure, migrations, and delivery analysis — 2026-11-04

## Outcome

The local SQLite path, deployment definitions, CI wiring, reverse proxy, and PWA delivery path were audited and corrected. The repository now has one clean Alembic head and a verified reversible SQLite migration chain. This record does not claim a live production deployment: MySQL, hosted CI, container image scanning, backup restore, and an approved production target still require external runtime evidence.

## Confirmed issues and implemented fixes

| Severity | Confirmed issue | Implemented correction |
| --- | --- | --- |
| Critical | The documented SQLite fallback could not migrate past `f41034e9ae2a`; direct foreign-key alteration is unsupported by SQLite. | Added dialect-safe batch operations, reversible constraint handling, and a safe nullable/backfill/non-null sequence for new job workflow fields. |
| High | ORM metadata and the migration head differed: later HR/statutory/workforce indexes, SQLite foreign keys, and interview completion uniqueness were absent or represented differently. | Added `ar12345678901`, reconciled indexes and SQLite constraints, and updated the one-head regression test. |
| High | The CI browser stack used three incompatible endpoints: Playwright `5177`, Vite/API proxy `28777`, and CI API `8177`. It also launched tests without a readiness wait. | Standardized CI and Playwright on UI `28778` and API `28777`, and added bounded service readiness waits. |
| High | Vite advertised `127.0.0.1:28778`, while the exact allowed frontend origin was `localhost:28778`; following Vite's URL caused login to fail with HTTP 403. | Standardized Vite dev/preview, Windows launchers, readiness probes, CI, and documentation on the canonical `localhost:28778` UI origin while preserving the loopback API proxy. |
| High | Production Compose omitted the Celery worker and scheduler and allowed migration/API startup before dependency health. Backend image HTTP health checks were inherited by non-HTTP containers. | Added worker and scheduler services, MySQL/Redis health gates, API restart/readiness behavior, and disabled the irrelevant inherited HTTP health check for migration/worker/scheduler containers. |
| High | Both Compose definitions connected backend services to the `mysql` hostname, but application settings rejected every non-loopback database host, so container startup would fail before connecting. | Added an exact database-host allowlist with loopback-only defaults; both Compose definitions explicitly opt their backend services into only the `mysql` hostname. |
| High | The service worker cached authenticated `/api` responses in a cache shared by browser accounts; Socket.IO polling under `/ws` was also eligible for caching. The worker itself had a JavaScript syntax error. | Bypassed Cache Storage for exact and nested API/realtime paths, scoped cache cleanup to `candidora-*`, bumped the cache generation, fixed syntax and notification assets, and restricted notification navigation to the same origin. |
| High | Production CSP blocked the inline service-worker registration; nginx cached stable `sw.js` for one year. Navigations could prefer a stale cached HTML shell. | Moved registration to an external same-origin script, made worker scripts revalidate, and changed navigation/HTML behavior to network-first with an offline shell fallback. |
| High | Nginx had no `/ws/` upgrade proxy and explicitly denied camera/microphone use needed by the interview browser adapter. | Added the WebSocket proxy headers and permitted same-origin camera, microphone, and display capture. |
| Medium | The primary Windows launcher was hard-coded to `D:\JOB_AGENT`, so it rejected this checkout. The SQLite fallback omitted the scheduler and leaked child processes after a failed health wait. | Made launchers repository-relative, bootstrapped configuration, started the local scheduler, and added failure cleanup. |
| Medium | Current documentation and `.env.example` mixed legacy `5177/8177/13367/16387` endpoints with the executable `28778/28777/28779/28780` contract. | Updated active setup, OAuth, troubleshooting, environment, and developer documentation. |
| Medium | CI used a mutable Trivy branch, an archived Semgrep action with an old engine, and actions affected by the Node 20 runner retirement. | Pinned current release tags, moved Gitleaks to v3, and replaced the archived Semgrep action with a pinned Semgrep CLI scan. |

## Phased execution and measurable completion criteria

| Phase | Completion criteria | Result |
| --- | --- | --- |
| 1. Baseline and topology | Enumerate launchers, ports, Compose services, proxy routes, CI jobs, Alembic heads, and active documentation; reproduce each suspected mismatch. | Complete. One prior head (`aq12345678901`) and all endpoint/service mismatches were reproduced. |
| 2. Local and schema repair | One Alembic head; fresh SQLite `upgrade head`; zero `alembic check` operations; `downgrade base`; second `upgrade head`; second clean drift check; seeded dev DB reaches the new head. | Complete. Head is `ar12345678901`; both drift checks were clean and the full reversible cycle passed. `.runtime/dev.db` was migrated and seeded. |
| 3. Delivery and runtime repair | Both Compose files parse; production defines API, migration, worker, scheduler, database, Redis, and frontend; CI URLs match executable defaults; launchers parse; production frontend builds; service-worker scripts pass syntax validation and cannot cache `/api` or `/ws`. | Static configuration and local build checks complete. Compose parsing, PowerShell parsing, workflow YAML parsing, Node syntax checks, and the Vite production build passed; built-image and PWA runtime behavior remain Phase 4 gates. |
| 4. Isolated production-equivalent verification | Fresh MySQL upgrade/check/downgrade/upgrade; Redis/Celery enqueue-and-consume test; built image health/readiness; Trivy/SBOM jobs; seeded Playwright suite. | Pending external/runtime evidence. No local MySQL installation or responsive Docker engine was available during this pass. |
| 5. Release and operations | Approved HTTPS target; production secrets and object storage; restore drill; key rotation; monitoring/alerts; controlled rollout and rollback evidence. | Pending operator-owned infrastructure and authorization. |

## Verification evidence

- Fresh isolated SQLite: `upgrade head` → `alembic check` → `downgrade base` → `upgrade head` → `alembic check`: passed; both checks reported no new operations.
- Current dev database: migrated and seeded at `ar12345678901`; credentials were written only to the ignored `.runtime/demo-login.txt`.
- `pytest tests/test_migration_graph.py tests/test_backup_scripts.py -q`: 2 passed.
- Ruff lint and format gates passed across `scripts`, `workers`, `scheduler`, all migrations, and the stable backend model/schema/event/HR service modules. Python bytecode compilation and the migration-graph test also passed. The modified PowerShell launchers parsed without syntax errors.
- Local Compose rendered normally. Production Compose rendered with `.env.production.example` and `--no-env-resolution` because an operator-owned `.env.production` was intentionally absent. No images were built and no containers were started or altered.
- Rendered Compose configuration confirms migration, API, worker, and scheduler services all receive `DATABASE_ALLOWED_HOSTS=["mysql"]`; default remote-host rejection and explicit environment-based `mysql` acceptance tests passed.
- CI and security workflow YAML parsing: passed.
- `node --check` for `sw.js` and `register-sw.js`: passed.
- `npm run typecheck` and `npm run build`: passed after the frontend changes in this work session.
- `git diff --check`: passed.

## Remaining production gates

November 6 revalidation: the dev SQLite database remains at `ar12345678901` with zero drift; both Compose configurations parse and both service-worker scripts pass syntax checks. Docker Desktop is installed but its engine/service is stopped. The user selected finishing local source checks and leaving infrastructure gates pending, so no daemon or containers were started.

- Run `scripts/check-migrations.py` and the complete backend suite on the guarded `jobagent_test` MySQL schema. SQLite success does not prove MySQL DDL, collation, precision, or concurrency behavior.
- Run the hosted workflows to exercise Redis/Celery, Playwright, Docker builds, Trivy, Gitleaks, Semgrep, and SBOM publication in their real runner environment.
- Verify PWA update, offline shell fallback, cache retirement, interview media permissions, and WebSocket upgrades in built nginx images with a real browser.
- Execute backup/restore, broker interruption/recovery, storage failure, key rotation, and rollback drills against an approved staging environment.
- Configure production ingress/TLS, S3, antivirus, OAuth/SMTP providers, monitoring, alerts, and secret management before any unrestricted live use.
