# Setup

Work only in `D:\JOB_AGENT`. `.venv`, `.cache`, `.runtime`, frontend dependencies, logs and screenshots are project-local. Do not repurpose ports or directories used by other agents.

1. Install dependencies with `uv sync --frozen --extra dev` and `npm ci` in `frontend`.
2. Generate `.env` with `python -m backend.bootstrap`. This never overwrites existing configuration and generates random JWT, encryption, MySQL user and root secrets.
3. Start MySQL/Redis with Docker or use the configured portable local MySQL. Apply `alembic upgrade head`.
4. Start API, worker, scheduler and frontend separately; `scripts/start-local.ps1` starts hidden Windows development processes on private ports.
5. Optional: run `python -m backend.seed`; sign-in credentials are written to `.runtime/demo-login.txt` only.

The portable MySQL package was downloaded from Oracle's official CDN into `.runtime/downloads`. Its executable and database live in `.runtime/mysql-local`. It binds only to 127.0.0.1:13367; no Windows service or global installation was created. Its root password is secured immediately after first initialization. `scripts/configure-local-mysql.py` verifies the actual server data directory before configuring anything and is a first-initialization helper, not a recurring launcher.

The local launcher calls `scripts/ensure-local-mysql.py` to restart that already-initialized instance when needed. It uses workspace-specific paths, loopback binding and port 13367; it never initializes or replaces an existing data directory. Do not rerun the first-initialization helper against this secured instance.

Local UI: `http://localhost:5177`. Use localhost consistently because the configured origin and session cookie must match. The API runs on port 8177. No external email is sent until SMTP or Gmail/Outlook OAuth is configured, authenticated, and a message explicitly authorized.
