# Candidora

A local end-to-end job-search, recruiting, and HR workspace built with React, TypeScript, FastAPI, SQLAlchemy, MySQL, Celery, and a separate scheduler. Manage resumes, independent roles, discovery, matching estimates, application review, recruiter contacts, email drafts, schedules, and run history.

Development and runtime artifacts stay inside the checked-out repository under `.venv`, `.cache`, and `.runtime`.

## Open the running application

- UI: http://localhost:28778
- API documentation: http://127.0.0.1:28777/docs
- Health: http://127.0.0.1:28777/api/health
- Demo sign-in: generated locally in `.runtime/demo-login.txt`.
- Create your own account on the sign-in screen for an empty, private workspace.

Demo records are explicitly marked illustrative. No seeded application or email was sent. Demo schedules are paused and demo contacts are not authorized for outreach.

## Capabilities and current boundaries

| Area | Implemented in source |
| --- | --- |
| Accounts | Argon2 passwords, HTTP-only JWT sessions, CSRF protection, session revocation, owner isolation, admin access, export, deletion |
| Resumes | PDF/DOCX/TXT upload, encrypted originals, versioned structured extraction, correction/reparse, safe failure tracking |
| Roles | Independent cards, + Add role, copy, edit, pause, delete, source/resume selection, preferences and limits |
| Discovery | Public Greenhouse and Lever board adapters, manual import, canonical URL and similarity deduplication, source provenance |
| Matching | Versioned explainable estimates, mandatory/preferred requirements, evidence/missing/uncertain output, filtering, agency applicant review |
| Recruitment | Agency registration and verification, isolated recruiter membership, moderated job drafts/publication, candidate applications |
| Applications | Shortlist, preparation, answer bank, human review, evidence-backed user-reported status history |
| Outreach | Contacts with provenance, templates, opt-in role-linked discovery drafts, editable previews, explicitly authorized scheduled SMTP/Gmail/Outlook delivery, failure handling |
| Automation | Per-role daily timezone schedules, durable database outbox, Celery + Redis, retries, dead-letter state, cancellation, notifications |
| Reporting | Dashboard, charts, role/source breakdowns, company tracking, admin audit/task views, service health |

Current source adapters **do not submit applications**. LinkedIn, Naukri, Indeed, and other restricted portals are marked **MANUAL**. Greenhouse/Lever discovery uses their public APIs; employer application API credentials are not assumed. The “automatic where permitted” role mode prepares these sources for human review and never invents success.

Matching is an explainable rules engine, **not an LLM service**. It stores the resume version, job requirements version, engine version, input hash, evidence, missing requirements, and uncertainty for each comparison; it never auto-rejects a candidate. Resume extraction is heuristic and requires candidate review. OCR and a semantic model provider are not configured in this repository, so scanned PDFs are reported as unreadable and semantic availability is explicitly false. Contact suggestions are limited to public hiring-role mailboxes found verbatim in imported job descriptions; they require review before outreach. Broader contact enrichment, provider delivery/open/reply tracking, production password recovery, and an actual cloud deployment are not included. Gmail/Outlook OAuth requires your provider client credentials; SMTP requires a supported server and credentials. See [email OAuth setup](docs/EmailOAuth.md), the [current integrated verification record](docs/analysis/2026-11-04-verification.md), and the [historical implementation ledger](docs/Implementation.md).

## Local development

Python 3.12+ and Node 22+ are required. Keep caches local:

```powershell
Set-Location <repository-root>
$env:UV_CACHE_DIR=(Join-Path (Get-Location) '.cache\uv')
$env:npm_config_cache=(Join-Path (Get-Location) '.cache\npm')
uv venv .venv
uv sync --frozen --extra dev
.venv\Scripts\python.exe -m backend.bootstrap --sqlite
.venv\Scripts\alembic.exe upgrade head
Set-Location frontend
npm ci
Set-Location ..
.\scripts\start-local.ps1 -Seed
```

Bootstrap preserves an existing `.env`. Without `--sqlite` it generates a MySQL configuration. The local launcher uses a separate database-polling worker and scheduler, useful on Windows when Docker is unavailable. Production uses Celery and Redis. Database hosts default to loopback-only; a non-loopback host requires an exact `DATABASE_ALLOWED_HOSTS` entry, and Compose explicitly allows only its `mysql` service name.

The normal local launcher verifies that the API and frontend are healthy before it reports success. It uses the dedicated local ports API `28777`, frontend `28778`, MySQL `28779`, and Redis `28780`. For an isolated SQLite-only run, use `.\scripts\start-local-fallback.ps1`; this avoids requiring the portable MySQL process.

For the full browser suite without touching the development database, run `.\scripts\run-e2e-isolated.ps1`. It creates a disposable SQLite database under `.runtime/tests/e2e`, starts an isolated API/frontend pair on ports `28887`/`28888`, runs Playwright, and stops only the processes it started. A failed run keeps its database and logs for diagnosis; a successful run removes the disposable database.

## Docker

```powershell
.venv\Scripts\python.exe -m backend.bootstrap
docker compose up --build -d
docker compose run --rm api python -m backend.seed
```

Stop only this application's processes using ports 28778, 28777, 28779, and 28780 before starting the Docker stack. Do not stop unrelated processes. Docker mounts MySQL, Redis, and uploads under `.runtime`. The migration service must succeed before API and workers start.

Compose configuration has been parsed locally, but that does not prove that the images build or the containerized services start correctly. Treat image builds, MySQL/Redis operation, Celery transport, nginx behavior, and hosted CI as release gates until they run successfully in an isolated environment.

## Tests

These commands are local verification checks, not production certification. The SQLite and mocked-provider checks do not satisfy the separate MySQL, Redis/Celery, built-container, hosted-CI, or live-provider release gates. The [integrated verification record](docs/analysis/2026-11-04-verification.md) records verified local results and unresolved gates; see the [testing guide](docs/Testing.md) for fixture safety and service prerequisites.

```powershell
.venv\Scripts\ruff.exe check backend workers scheduler tests scripts
.venv\Scripts\ruff.exe format --check backend workers scheduler tests scripts
$env:TEST_DATABASE_URL='sqlite:///file:candidora-test?mode=memory&cache=shared&uri=true'
.venv\Scripts\python.exe -m pytest
Remove-Item Env:TEST_DATABASE_URL
.venv\Scripts\pip-audit.exe -r requirements.lock --disable-pip
Set-Location frontend
npm test
npm run typecheck
npm run build
npm audit --audit-level=low
$env:PLAYWRIGHT_BROWSERS_PATH=(Join-Path (Resolve-Path '..') '.cache\playwright')
npx playwright install chromium
npm run test:e2e
```

Browser tests require the application and demo account running. The database fixtures reset their target schema, refuse normal SQLite/development paths, and accept only in-memory SQLite, SQLite files beneath `.runtime/tests`, or non-SQLite databases whose names end in `_test`. The guarded MySQL checks are `scripts/test-mysql.py` and `scripts/check-migrations.py`; run them only with a provisioned isolated `jobagent_test` service. Local test results and browser screenshots are under `.runtime` and `frontend/playwright-report`.

## Documentation

[Architecture](docs/Architecture.md) · [Scaling plan](docs/Scaling.md) · [Database](docs/Database.md) · [API](docs/API.md) · [Complete requirements traceability](docs/roadmap/Complete-Platform-Requirements-Traceability.md) · [Setup](docs/Setup.md) · [Configuration](docs/Configuration.md) · [Scheduler](docs/Scheduler.md) · [Source adapters](docs/SourceAdapters.md) · [Security](docs/Security.md) · [Testing](docs/Testing.md) · [Deployment](docs/Deployment.md) · [Troubleshooting](docs/Troubleshooting.md)
