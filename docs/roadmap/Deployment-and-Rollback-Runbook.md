# Deployment and Rollback Runbook

## Prerequisites

Authorized target/version, release owner, approved configuration/secrets, current backup and restore evidence, migration review, monitoring destination, rollback approver, and a test window. If any is absent, stop.

## Sequence

1. Verify artifact/source revision and locked dependency checks.
2. Validate environment without printing secrets.
3. Confirm target database and backup freshness.
4. Review migration and run the approved one-shot migration.
5. Start API, worker, scheduler, broker, and frontend in dependency order.
6. Check liveness `/api/health` and readiness `/api/ready`.
7. Run synthetic smoke checks for login, profile, resume, job, application, agency authorization, and admin boundaries.
8. Observe errors, latency, queue age, storage, database, and provider state.

## Stop/rollback

Stop promotion for failed migration, readiness, repeated 5xx, tenant-isolation failure, missing storage, queue corruption, or unsafe provider ambiguity. Application rollback is allowed only when schema-compatible. Do not automatically downgrade a production database. Preserve evidence and use an approved forward fix or restore procedure. No restore or rollback has been executed in this environment.
