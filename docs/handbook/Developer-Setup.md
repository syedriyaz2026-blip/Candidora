# Developer Setup

## Prerequisites

Windows PowerShell, Python 3.12 or newer with the repository virtual environment, Node.js 22, npm, and optionally Docker Desktop for the Compose path. Work from the repository root.

## Install and configure

Use the existing `.venv` and `frontend\package-lock.json`. Copy configuration through an approved channel into `.env`; required names include `JWT_SECRET`, `ENCRYPTION_KEY`, `DATABASE_URL`, `FRONTEND_ORIGIN`, `REDIS_URL`, storage and cookie settings, and optional SMTP/OAuth variables. Never commit or print values.

## Start local services

```powershell
.venv\Scripts\python.exe -m backend.bootstrap --sqlite
.venv\Scripts\python.exe scripts\ensure-local-mysql.py
.venv\Scripts\python.exe -m alembic upgrade head
.\scripts\start-local.ps1
```

The script starts API `127.0.0.1:28777`, frontend `localhost:28778`, local worker, and scheduler. Open `http://localhost:28778`. Logs are in `.runtime`. Stop only the processes started for the task; do not reset the database.

## Checks

```powershell
.venv\Scripts\pytest.exe -q
.venv\Scripts\ruff.exe check backend workers scheduler tests scripts
Set-Location frontend; npm ci; npm test -- --run; npm run typecheck; npm run build
```

For guarded isolated MySQL evidence use `scripts\check-migrations.py` and `scripts\test-mysql.py`. Docker configuration can be validated with `docker compose config`; starting the stack requires an approved isolated environment.

## Troubleshooting

Check `/api/health` for process liveness and `/api/ready` for database/storage readiness. Inspect `.runtime\*-error.log`. Port conflicts are reported by the launcher. Missing Redis is expected in local polling mode but blocks production-like Celery verification. Do not expose `.env` or reset data while troubleshooting.
