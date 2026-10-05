# Deployment and Operations

Docker Compose defines MySQL, Redis, migration, API, Celery worker, scheduler, and frontend services. The local launcher instead uses MySQL plus direct polling worker/scheduler. Deployment ordering is database availability, migration, API health, then dependent services. `/api/health` is liveness; `/api/ready` checks database, storage, and production broker; `/api/system-health` is authenticated diagnostic visibility.

Configuration names are documented in `backend/config.py` and must be supplied through approved secrets. Logs are local `.runtime` files in development. Central monitoring, alert routing, backup/restore, production ingress, and rollback rehearsal are not verified. Use `docs/roadmap/Deployment-and-Rollback-Plan.md`, `Operational-Monitoring-Plan.md`, and `Alerting-and-Thresholds.md` before any release. Production deployment requires an authorized target, backup evidence, owner, observation window, and approval.
