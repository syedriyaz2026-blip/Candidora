# Candidora

A complete local job-search workspace built with React, TypeScript, FastAPI, SQLAlchemy, MySQL, Celery, and a separate scheduler. Manage resumes, independent roles, discovery, matching estimates, application review, recruiter contacts, email drafts, schedules, and run history.

All development and runtime artifacts for this installation live in **D:\JOB_AGENT**.

## Open the running application

- UI: http://localhost:5177
- API documentation: http://127.0.0.1:8177/docs
- Health: http://127.0.0.1:8177/api/health
- Demo sign-in: generated locally in `.runtime/demo-login.txt`.
- Create your own account on the sign-in screen for an empty, private workspace.

Demo records are explicitly marked illustrative. No seeded application or email was sent. Demo schedules are paused and demo contacts are not authorized for outreach.

## Capabilities and current boundaries

| Area | Available |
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

Matching is an explainable rules engine, **not an LLM service**. It stores the resume version, job requirements version, engine version, input hash, evidence, missing requirements, and uncertainty for each comparison; it never auto-rejects a candidate. Resume extraction is heuristic and requires candidate review. OCR and a semantic model provider are not configured in this repository, so scanned PDFs are reported as unreadable and semantic availability is explicitly false. Contact suggestions are limited to public hiring-role mailboxes found verbatim in imported job descriptions; they require review before outreach. Broader contact enrichment, provider delivery/open/reply tracking, production password recovery, and an actual cloud deployment are not included. Gmail/Outlook OAuth requires your provider client credentials; SMTP requires a supported server and credentials. See [email OAuth setup](docs/EmailOAuth.md) and [implementation status](docs/Implementation.md) for acceptance gaps and verification evidence.

## Local development

Python 3.12+ and Node 22+ are required. Keep caches local:

```powershell
Set-Location D:\JOB_AGENT
$env:UV_CACHE_DIR='D:\JOB_AGENT\.cache\uv'
$env:npm_config_cache='D:\JOB_AGENT\.cache\npm'
uv venv .venv
uv sync --frozen --extra dev
.venv\Scripts\python.exe -m backend.bootstrap --sqlite
.venv\Scripts\alembic.exe upgrade head
Set-Location frontend
npm ci
Set-Location ..
.\scripts\start-local.ps1 -Seed
```

Bootstrap preserves an existing `.env`. Without `--sqlite` it generates a MySQL configuration. The local launcher uses a separate database-polling worker and scheduler, useful on Windows when Docker is unavailable. Production uses Celery and Redis. The current installation is configured for the portable MySQL instance on port 28779. Database access is local-only: SQLite and loopback MySQL hosts are accepted; remote database hosts are rejected during startup.

The normal local launcher verifies that the API and frontend are healthy before it reports success. It uses the dedicated local ports API `28777`, frontend `28778`, MySQL `28779`, and Redis `28780`. For an isolated SQLite-only run, use `.\scripts\start-local-fallback.ps1`; this avoids requiring the portable MySQL process.

## Docker

```powershell
.venv\Scripts\python.exe -m backend.bootstrap
docker compose up --build -d
docker compose run --rm api python -m backend.seed
```

Stop only this application's processes using ports 28778, 28777, 28779, and 28780 before starting the Docker stack. Do not stop unrelated processes. Docker mounts MySQL, Redis, and uploads under `.runtime`. The migration service must succeed before API and workers start.

## Tests

The current local verification passes the backend suite, frontend component tests (**7 passed**), strict TypeScript, and the production frontend build. MySQL migration execution, Redis/Celery transport, live provider delivery, browser execution, and legacy Ruff cleanup remain environment-dependent or separate quality work; see the [testing guide](docs/Testing.md), [implementation ledger](docs/Implementation.md), and [scaling plan](docs/Scaling.md).

```powershell
.venv\Scripts\pytest.exe
.venv\Scripts\python.exe scripts\test-mysql.py
Set-Location frontend
npm test
npm run build
$env:PLAYWRIGHT_BROWSERS_PATH='D:\JOB_AGENT\.cache\playwright'
npx playwright install chromium
npm run test:e2e
```

Browser tests require the application and demo account running. Database tests reset only the isolated test schema; the MySQL helper checks the expected port and uses `jobagent_test`. Local test results and browser screenshots are under `.runtime` and `frontend/playwright-report`.

## Documentation

[Architecture](docs/Architecture.md) · [Scaling plan](docs/Scaling.md) · [Database](docs/Database.md) · [API](docs/API.md) · [Setup](docs/Setup.md) · [Configuration](docs/Configuration.md) · [Scheduler](docs/Scheduler.md) · [Source adapters](docs/SourceAdapters.md) · [Security](docs/Security.md) · [Testing](docs/Testing.md) · [Deployment](docs/Deployment.md) · [Troubleshooting](docs/Troubleshooting.md)
