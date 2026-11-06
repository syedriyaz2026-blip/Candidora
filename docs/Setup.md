# Setup

Run commands from the repository root. `.venv`, `.cache`, `.runtime`, frontend dependencies, logs and screenshots are project-local. Do not repurpose ports or directories used by other applications.

1. Install dependencies with `uv sync --frozen --extra dev` and `npm ci` in `frontend`.
2. Generate `.env` with `python -m backend.bootstrap` for MySQL, or add `--sqlite` for the database-free fallback. This never overwrites existing configuration and generates random secrets.
3. For MySQL, start MySQL/Redis with Docker or use the configured portable local instance. Apply `alembic upgrade head` for either database.
4. Start API, worker, scheduler and frontend with `scripts/start-local.ps1`; use `scripts/start-local-fallback.ps1` to force the isolated SQLite database. Both start hidden Windows development processes on private ports.
5. Optional: run `python -m backend.seed`; sign-in credentials are written to `.runtime/demo-login.txt` only.

If the optional portable MySQL package is installed, its executable and database live in `.runtime/mysql-local`. It binds only to `127.0.0.1:28779`; no Windows service or global installation is created. Its root password is secured immediately after first initialization. `scripts/configure-local-mysql.py` verifies the actual server data directory before configuring anything and is a first-initialization helper, not a recurring launcher.

The local launcher calls `scripts/ensure-local-mysql.py` to restart that already-initialized instance when needed. It uses workspace-specific paths, loopback binding and port `28779`; it never initializes or replaces an existing data directory. Do not rerun the first-initialization helper against this secured instance.

Local UI: `http://localhost:28778`. Use localhost consistently because the configured origin and session cookie must match. The API runs on port `28777`. No external email is sent until SMTP or Gmail/Outlook OAuth is configured, authenticated, and a message explicitly authorized.
