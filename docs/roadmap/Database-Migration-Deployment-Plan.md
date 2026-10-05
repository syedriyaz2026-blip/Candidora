# Database Migration Deployment Plan

Alembic uses `database/migrations`, with current head `i12345678901`. Local development supports SQLite; Compose/deployment configuration targets MySQL. Migration execution is a separate step before API/worker/scheduler startup.

Before a real migration, resolve and record the target host/database, confirm it is the approved environment, verify backup/restore evidence, inspect generated SQL and compatibility, and obtain release authorization. Use a separate migration/runtime principal where supported. Never run a destructive test against the application database.

Historical guarded evidence passed isolated `jobagent_test` upgrade, drift check, downgrade, re-upgrade, and timestamp precision validation. This is historical evidence, not proof of production upgrade safety. Production rollback must use a reviewed forward fix or approved restore; automatic downgrade is not supported.
