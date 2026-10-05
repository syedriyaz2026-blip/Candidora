# Environment Configuration Reference

Values below are names and safe placeholders only. Source of truth is `backend/config.py` and `.env.example`.

| Variable | Required | Purpose / consumer | Secret |
|---|---|---|---|
| `APP_ENV` | Yes | development/testing/production behavior | No |
| `JWT_SECRET` | Yes | session signing | Yes |
| `ENCRYPTION_KEY` | Yes | encrypted resume/provider data | Yes |
| `DATABASE_URL` | Yes | SQLAlchemy database | Contains credentials; secret |
| `DB_POOL_SIZE`, `DB_MAX_OVERFLOW`, `DB_POOL_TIMEOUT`, `DB_POOL_RECYCLE` | Optional | DB pool controls | No |
| `REDIS_URL` | Optional locally; required for production broker path | Redis/Celery | May contain credentials |
| `FRONTEND_ORIGIN`, `COOKIE_SECURE` | Yes | origin/cookie security | No |
| `STORAGE_PATH`, `MAX_UPLOAD_MB` | Yes/defaulted | encrypted file storage and upload bound | No |
| `ALLOW_REGISTRATION`, `SESSION_HOURS` | Optional | account/session policy | No |
| `SMTP_*`, `EMAIL_DAILY_LIMIT` | Optional | email provider | May contain credentials |
| `GOOGLE_*`, `MICROSOFT_*` | Optional | OAuth providers | Yes where populated |
| `MYSQL_DATABASE`, `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_ROOT_PASSWORD` | Compose only | MySQL initialization | Passwords |

Production validation in `backend/config.py` requires secure cookies, MySQL, and an HTTPS frontend origin. Missing required secrets fail settings initialization without printing values. `.env.example` contains placeholders only; local `.env` was not copied into this document.
