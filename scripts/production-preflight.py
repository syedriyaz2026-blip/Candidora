"""Fail-fast checks for production configuration before deployment."""

import os
import sys


def main() -> int:
    required = [
        "JWT_SECRET",
        "ENCRYPTION_KEY",
        "MYSQL_PASSWORD",
        "MYSQL_ROOT_PASSWORD",
        "REDIS_PASSWORD",
        "S3_BUCKET",
        "S3_REGION",
        "ANTIVIRUS_COMMAND",
    ]
    missing = [name for name in required if not os.getenv(name, "").strip()]
    if missing:
        print("Missing production settings: " + ", ".join(missing))
        return 1
    if os.getenv("APP_ENV") != "production":
        print("APP_ENV must be production")
        return 1
    if not os.getenv("FRONTEND_ORIGIN", "").startswith("https://"):
        print("FRONTEND_ORIGIN must use HTTPS")
        return 1
    if os.getenv("COOKIE_SECURE", "").lower() != "true":
        print("COOKIE_SECURE must be true")
        return 1
    if os.getenv("ALLOW_REGISTRATION", "true").lower() == "true":
        print("ALLOW_REGISTRATION must be false for the initial production release")
        return 1
    if os.getenv("RATE_LIMIT_STORAGE_URI", "memory://") == "memory://":
        print("RATE_LIMIT_STORAGE_URI must use shared Redis")
        return 1
    for name in ("JWT_SECRET", "MYSQL_PASSWORD", "MYSQL_ROOT_PASSWORD", "REDIS_PASSWORD"):
        value = os.getenv(name, "")
        if value.startswith(("CHANGE_ME", "REPLACE_ME", "GENERATE_", "example")):
            print(f"{name} still contains a placeholder")
            return 1
    print("Production preflight passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
