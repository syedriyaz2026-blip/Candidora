"""Generate development configuration within this workspace; never overwrite existing secrets."""

import argparse
import secrets

from cryptography.fernet import Fernet

from backend.config import ROOT


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sqlite", action="store_true", help="Local fallback only; production uses MySQL")
    args = parser.parse_args()
    runtime = ROOT / ".runtime"
    runtime.mkdir(exist_ok=True)
    target = ROOT / ".env"
    if target.exists():
        print("Existing .env preserved")
        return
    password = secrets.token_urlsafe(24)
    database = (
        "sqlite:///.runtime/dev.db"
        if args.sqlite
        else (f"mysql+pymysql://jobagent:{password}@127.0.0.1:28779/jobagent?charset=utf8mb4")
    )
    values = {
        "APP_ENV": "development",
        "JWT_SECRET": secrets.token_urlsafe(48),
        "ENCRYPTION_KEY": Fernet.generate_key().decode(),
        "DATABASE_URL": database,
        "MYSQL_DATABASE": "jobagent",
        "MYSQL_USER": "jobagent",
        "MYSQL_PASSWORD": password,
        "MYSQL_ROOT_PASSWORD": secrets.token_urlsafe(24),
        "REDIS_URL": "redis://127.0.0.1:28780/0",
        "FRONTEND_ORIGIN": "http://localhost:28778",
        "COOKIE_SECURE": "false",
    }
    with target.open("x", encoding="utf-8") as output:
        output.write("\n".join(f"{k}={v}" for k, v in values.items()) + "\n")
    print("Created workspace-local .env with random secrets (not printed).")


if __name__ == "__main__":
    main()
