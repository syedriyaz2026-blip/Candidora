# Operational Monitoring Plan

**Date:** 2026-10-04  
**Scope:** local development and future controlled staging

## Current verified visibility

- `/api/health` is a cheap liveness probe and returns only process status.
- `/api/ready` checks database connectivity, resume storage directory availability, and the broker only when `APP_ENV=production`; it uses one bounded `SELECT 1` and one-second Redis socket timeouts.
- Authenticated `/api/system-health` reports database, Redis, worker/scheduler heartbeat age, task counts, and email configuration to an authorized user.
- API request logs are JSON records containing request ID, method, path, status, and duration. Exception logs contain only path and exception type.
- Local API, worker, scheduler, and frontend logs are written under `.runtime`.

## Coverage limits

No centralized log store, metrics backend, dashboard, alert router, uptime monitor, backup-age monitor, or production observation window is configured or verified. Docker Compose definitions exist, but the production-like Redis/Celery path was not started and Redis is unavailable in the current local runtime. These controls are therefore implementation and local-test evidence, not continuous monitoring.

## Collection plan for staging

Capture aggregate request rate, 4xx/5xx rate, latency, readiness failures, database errors, task age/status, lease recovery, scheduler heartbeat age, notification delivery failures, provider error class, storage free space, and process restarts. Exclude credentials, cookies, tokens, resume text, email bodies, candidate names, and raw provider payloads. Retain logs and metrics according to the deployment's approved policy.

## Operating cadence

Before each release, run the smoke and reliability checks in `Reliability-Test-Results.md`. During staging, review the proposed thresholds in `Alerting-and-Thresholds.md` and tune them against observed baselines. Production activation requires an approved monitoring destination, escalation owner, backup evidence, and a tested rollback.
