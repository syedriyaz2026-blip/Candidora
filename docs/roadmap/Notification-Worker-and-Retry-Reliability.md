# Notification Worker and Retry Reliability

The local worker claims tasks atomically, leases them, increments attempts, and applies bounded exponential retry delays. Failed email tasks become `RETRY` until the limit, then `DEAD`; ambiguous email sends are set to `ACTION_REQUIRED` and are not resent. Each worker execution owns a database session.

No Redis/Celery broker, multi-worker deployment, crash-recovery drill, or provider timeout integration test was run. Queue backlog, oldest pending age, and worker heartbeat metrics are proposed operational requirements rather than active monitoring evidence.
