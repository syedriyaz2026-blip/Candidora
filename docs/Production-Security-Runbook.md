# Production security runbook

Before deployment:

Run `python scripts/production-preflight.py` against the production environment
before `docker compose -f docker-compose.production.yml up -d`. The production
Compose file does not publish MySQL or Redis ports; expose only the frontend
through an HTTPS reverse proxy or load balancer.

1. Provide `APP_ENV=production`, an HTTPS `FRONTEND_ORIGIN`, `COOKIE_SECURE=true`,
   MySQL over TLS, private S3-compatible storage, and an antivirus command.
2. Load `JWT_SECRET`, `ENCRYPTION_KEY`, database, SMTP, OAuth, and storage
   credentials from a managed secret store. Never copy `.env` into an image.
3. Run `alembic upgrade head` from a one-shot migration job, then start the API.
4. Place the frontend behind HTTPS and a WAF/load balancer. Allow inbound traffic
   only to HTTPS; do not expose MySQL or Redis publicly.
5. Run `scripts/create-database-backup.py`, create a checksum manifest, copy the
   encrypted backup off-site, and verify it with `scripts/verify-database-backup.py`.
6. Perform a restore drill before the first release and at least quarterly.
7. Enable repository MFA, protected branches, required reviews, Dependabot,
   secret scanning, and the security workflow in `.github/workflows/security.yml`.
8. Review audit alerts, session revocation, backup results, and dependency
   findings during every release.

Production is not approved until backup restoration, incident contacts, RTO/RPO,
privacy/retention policy, and external security testing have recorded evidence.
