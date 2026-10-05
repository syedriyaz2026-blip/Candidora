# Deployment

Compose defines separate MySQL, Redis, migration, API, frontend, worker and scheduler services. API/worker/scheduler use the same backend image but different commands. Production images run as non-root users. Runtime files are separate from image code. Backend dependencies are hash-locked in `requirements.lock`; frontend uses `package-lock.json`.

1. Provision HTTPS ingress and a domain, production MySQL/Redis, backup storage and a secret manager.
2. Set APP_ENV=production, COOKIE_SECURE=true, FRONTEND_ORIGIN to the exact HTTPS origin, a strong JWT secret and Fernet key. Use distinct database migration/runtime principals and private network addresses.
3. Run migrations in a one-shot release job; do not create schema automatically at API startup.
4. Start API, worker and one scheduler deployment; check heartbeats and a controlled discovery run.
5. Configure a supported SMTP endpoint/from address or register Gmail/Outlook OAuth clients using EmailOAuth.md. Verify authentication before authorizing an actual message.
6. Test restore, credential rotation, monitoring, capacity and account recovery before exposing signups.

For a large deployment, use multiple stateless API replicas behind a WAF/load balancer, keep the sum of `DB_POOL_SIZE` plus `DB_MAX_OVERFLOW` across replicas below the database connection budget, and split Celery workers by discovery, document parsing and email delivery workloads. Use managed MySQL/Redis with failover, object storage for encrypted resume blobs, distributed rate limits and queue/slow-query metrics. The concrete capacity gates and failure drills are maintained in [Scaling](Scaling.md).

The local compose file publishes services only to loopback. Its `.runtime` bind mounts keep this user's development files in the requested workspace. A production deployment should replace them with appropriately secured managed volumes and TLS endpoints. Linux bind mount ownership must allow UID 10001 to write uploads; provision that directory explicitly.

The GitHub workflow defines lint, strict frontend build, unit/integration/MySQL tests, migration up/down/drift, audits, browser tests and Docker image builds. Its deployment-handoff job is manually triggered and environment-gated. There is no target cloud/registry configuration and no deployment was performed.

Do not describe this repository as independently certified production-ready. Live provider OAuth needs client configuration and account consent; application submission adapters and operational security gaps are explicitly listed in README and Security.md. Complete those appropriate to your deployment before live unrestricted use.
