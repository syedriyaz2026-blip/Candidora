# Environment Configuration Reference

Values below are names and safe placeholders only. Source of truth is `backend/config.py` and `.env.example`.

| Variable | Required | Purpose / consumer | Secret |
|---|---|---|---|
| `APP_ENV` | Yes | development/testing/production behavior | No |
| `JWT_SECRET` | Yes | session signing | Yes |
| `ENCRYPTION_KEY` | Yes | encrypted resume/provider data | Yes |
| `DATABASE_URL` | Yes | SQLAlchemy database | Contains credentials; secret |
| `DATABASE_ALLOWED_HOSTS` | Optional locally; required for a non-loopback database | JSON list of exact database hostnames permitted by configuration | No |
| `DB_POOL_SIZE`, `DB_MAX_OVERFLOW`, `DB_POOL_TIMEOUT`, `DB_POOL_RECYCLE` | Optional | DB pool controls | No |
| `REDIS_URL` | Optional locally; required for production broker path | Redis/Celery | May contain credentials |
| `FRONTEND_ORIGIN`, `COOKIE_SECURE` | Yes | origin/cookie security | No |
| `STORAGE_PATH`, `MAX_UPLOAD_MB` | Yes/defaulted | encrypted file storage and upload bound | No |
| `STORAGE_BACKEND` | Optional locally; `s3` required in production | `local` encrypted files or S3-compatible object storage | No |
| `S3_BUCKET`, `S3_REGION`, `S3_ENDPOINT`, `S3_ACCESS_KEY`, `S3_SECRET_KEY` | Required when `STORAGE_BACKEND=s3` | Object storage client and readiness bucket check | Access key/secret key |
| `ANTIVIRUS_COMMAND` | Required in production; optional locally | Bounded fail-closed upload scanner command; use `{path}` to control file placement | No, but command access is sensitive |
| `ALLOW_REGISTRATION`, `SESSION_HOURS` | Optional | account/session policy | No |
| `SMTP_*`, `EMAIL_DAILY_LIMIT` | Optional | email provider | May contain credentials |
| `GOOGLE_*`, `MICROSOFT_*` | Optional | OAuth providers | Yes where populated |
| `MYSQL_DATABASE`, `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_ROOT_PASSWORD` | Compose only | MySQL initialization | Passwords |

Production validation in `backend/config.py` requires secure cookies, MySQL, an HTTPS frontend origin, configured S3-compatible storage, and an antivirus scanner command. Readiness performs a bounded bucket check for S3 and a directory check for local storage. Missing required secrets fail settings initialization without printing values. `.env.example` contains placeholders only; local `.env` was not copied into this document.
