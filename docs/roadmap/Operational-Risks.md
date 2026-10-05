# Operational Risks

**Current status:** Operational controls are incomplete for production.

| Risk | Evidence | Impact | Required action |
|---|---|---|---|
| No continuous monitoring or alert routing | No metrics backend, dashboard, or alert destination configured | Outages may be discovered late | Configure approved staging/production monitoring and escalation |
| Redis/Celery path unverified | Redis port unavailable locally; Compose not started | Background processing may stall or differ from local polling | Run isolated broker/worker reliability tests |
| Backup/restore unverified | No restore drill evidence | Recovery time and data recoverability unknown | Perform approved isolated restore drill |
| Provider delivery unverified | SMTP/OAuth credentials absent; no live sends | Notifications/provider workflows may fail or duplicate | Use controlled non-production provider tests |
| Production ingress and rollback unverified | No authorized production target or observation window | Unsafe release/recovery decisions | Establish deployment owner, TLS/ingress, rollback, and smoke gates |
| Thresholds are proposals | No service-level objectives or baseline window | Alert noise or missed incidents | Review thresholds during staging and assign owners |
| Local logs are file-based | `.runtime` logs only | Evidence can be lost or fragmented | Centralize sanitized logs before production |

Database safety remains a hard constraint: connectivity failures must not trigger automatic reset or recreation. Recovery requires an approved plan, preserved evidence, and explicit authorization for any destructive action.
