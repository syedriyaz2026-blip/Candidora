# Alerting and Thresholds

**Status:** Proposed thresholds; no alert delivery is configured or verified.

The values below are starting points for staging review, not established service-level objectives.

| Alert | Proposed trigger | Severity | First checks | Recovery / escalation |
|---|---|---|---|---|
| Application unavailable | Liveness fails 3 times in 5 minutes | Critical | Frontend/backend runbook; inspect process and ingress | Restart only through approved deployment procedure; escalate if repeated |
| Readiness failure | `/api/ready` non-ready for 2 minutes | High | Database, storage, and broker status | Follow dependency runbook; do not reset DB |
| HTTP errors | 5xx above 5% for 5 minutes | High | Request logs by request ID; recent deploy | Roll back only after evidence and approval |
| Latency | p95 above 2 seconds for 10 minutes | Medium | Endpoint and DB error/slow-query trends | Reduce load or investigate query/pool saturation |
| Worker stalled | No worker heartbeat for 3 minutes | High | Task leases, worker log, broker availability | Restart worker safely; inspect duplicate/expired leases |
| Scheduler stalled | No scheduler heartbeat for 3 minutes | High | Scheduler log and service heartbeat | Restart scheduler safely; inspect missed dispatches |
| Task failures | Dead tasks or retry rate above 10% in 15 minutes | High | Task type, sanitized error category, provider state | Use task retry controls only after idempotency review |
| Notification backlog | Pending deliveries older than 15 minutes | High | Delivery status, SMTP/provider health | Pause retries if duplicate side effects are possible |
| Storage exhaustion | Free space below 15% | Medium | Volume usage and upload failures | Expand/clean only under retention policy; preserve evidence |
| Database failure | Readiness DB check fails twice in 1 minute | Critical | DB service, pool, migration state | Follow DB runbook; no automatic recreate/reset |
| Provider outage | Same provider error class for 5 minutes | Medium | Adapter health and rate limits | Disable affected source or use manual fallback |

False positives are possible during deploys, planned maintenance, local shutdown, and provider rate limiting. Alert routing, ownership, paging policy, and approved thresholds must be established before production release. No test alerts were sent to real destinations.
