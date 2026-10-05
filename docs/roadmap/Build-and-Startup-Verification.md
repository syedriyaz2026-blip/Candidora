# Build and Startup Verification

## Executed evidence

- `.venv\Scripts\alembic.exe heads` — PASS; head `i12345678901`.
- `docker compose config --quiet` — PASS; configuration rendered successfully.
- Frontend `npm test -- --run` — PASS; 7 tests.
- Frontend `npm run typecheck` — PASS.
- Frontend `npm run build` — PASS; 2,189 modules transformed.
- Existing local API liveness smoke — HTTP 200 previously verified.

An initial `npm` command from the repository root failed because `package.json` is under `frontend`; the correct frontend commands above passed. The already-running API process predates `/api/ready`, so live readiness verification requires a normal restart of that process; source-level focused tests cover the route.

Local startup is documented in `docs/handbook/Developer-Setup.md` and `scripts/start-local.ps1`. No deployment or production startup occurred.
