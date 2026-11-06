# Testing

## Current evidence

The [integrated verification record](analysis/2026-11-04-verification.md) is the source for the current checkout's verified local results and unresolved gates. Counts in the [implementation ledger](Implementation.md) belong to their dated historical checkpoints and must not be treated as current evidence.

Local SQLite, mocked-provider, static, build, or Compose-parse success is not production certification. Fresh MySQL, Redis/Celery, built-container, hosted-CI, live-provider, backup/restore, and target-environment operational evidence remain separate release gates.

## Safe backend fixtures

`pytest` defaults to a process-specific SQLite file beneath `.runtime/tests`. For a reproducible named shared-memory run from PowerShell:

```powershell
$env:TEST_DATABASE_URL='sqlite:///file:candidora-test?mode=memory&cache=shared&uri=true'
.venv\Scripts\python.exe -m pytest
Remove-Item Env:TEST_DATABASE_URL
```

The autouse database fixture resets its target schema. Collection refuses normal SQLite/development paths: SQLite must be in memory or beneath `.runtime/tests`, and a non-SQLite database name must end in `_test`. Test uploads use a process-specific directory and rate-limit state uses isolated in-memory storage. These guards reduce accidental damage but do not make customer data an acceptable test target.

Provider tests use fixtures or local transports; they do not prove a live account connection, delivery, callback, payment, or external application submission.

## Local source gates

Run from the repository root after installing the locked development dependencies:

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
Set-Location ..
```

Dependency audits report known upstream advisories at the time they run; they do not replace application security testing or an independent review.

On a memory-constrained workstation, use `npm test -- --maxWorkers=1` to run the same frontend cases with bounded worker memory. The final local acceptance run used this option after parallel Vitest workers timed out during startup; all test assertions remained enabled.

## Browser and service gates

Playwright requires the local API and frontend plus the development seed. It exercises local candidate, HR, realtime, settings, outreach-without-send, theme, and responsive workflows. It does not contact an employer or prove a live provider integration.

```powershell
$env:PLAYWRIGHT_BROWSERS_PATH=(Join-Path (Get-Location) '.cache\playwright')
Set-Location frontend
npx playwright install chromium
npm run test:e2e
Set-Location ..
```

Browser reports are written to `frontend/playwright-report`; other generated results and screenshots stay beneath `.runtime`.

For MySQL, provision the isolated `jobagent_test` database and use the guarded helpers below. They must never target the development or production schema:

```powershell
.venv\Scripts\python.exe scripts\test-mysql.py
.venv\Scripts\python.exe scripts\check-migrations.py
```

The MySQL helpers do not verify Redis/Celery, container startup, nginx, hosted CI, object storage, antivirus, providers, or production operations. The hosted workflow defines those additional jobs, but its configuration is not evidence that they ran successfully.
