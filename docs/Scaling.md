# Scaling plan for a 1-million-user service

Job Agent is now structured so the web tier can scale horizontally, but a million-user deployment is an infrastructure program rather than a single code change. The target architecture is:

```text
CDN/WAF + rate limits
        ↓
Multiple stateless API replicas ──→ MySQL primary + read replicas
        │                                      │
        ├──→ Redis HA (broker, short-lived cache, distributed limits)
        │             ↓
        └──→ Celery worker pools ──→ object storage / provider APIs
```

## Implemented foundation

- Tenant-scoped queries remain the ownership boundary.
- MySQL connection-pool size, overflow, timeout and recycle settings are operator-configurable.
- Hot tenant/list paths have composite indexes for jobs, matches, applications, schedules, runs, tasks and notifications.
- The API is stateless apart from database-backed sessions and encrypted storage; replicas can sit behind a load balancer.
- Durable tasks remain database-backed and Celery is configured for late acknowledgements, single-prefetch execution, broker retry, worker recycling and bounded visibility.
- Dashboard and company reports use aggregate queries and bounded projections instead of loading complete job/application/email entities into memory.
- Job list cards enrich a page with batched match/source/application queries instead of an N+1 query pattern.
- Frontend routes are lazy-loaded so the initial bundle does not include every workspace screen.
- Response compression reduces repeated JSON transfer for larger dashboard and list responses.

## Required before public scale

1. Provision managed MySQL with backups, failover, read replicas and tested restore procedures. Move large resume bytes to object storage with malware scanning and signed download URLs; keep only metadata and keys in MySQL.
2. Run multiple API replicas behind a WAF/load balancer with distributed request limits, TLS termination, health-based routing and connection-pool budgets. Set the sum of replica pools below the database connection limit.
3. Run Redis in a highly available configuration. Separate broker, cache and rate-limit namespaces, and monitor queue depth, oldest task age and dead-letter growth.
4. Split worker pools by workload: discovery/provider I/O, document parsing, email delivery and notifications. Assign independent concurrency and rate limits per provider.
5. Add metrics/traces for request latency, database pool saturation, slow queries, queue latency, task retries, provider response codes, email ambiguity and tenant-level quotas. Never emit resume contents, passwords, tokens or email bodies.
6. Load-test representative tenants and fan-out patterns. Establish SLOs for API p95/p99, discovery completion, queue age, email authorization latency and recovery after provider/database failure.
7. Introduce archival/retention jobs before tables become operationally large. Partition or shard only after measured access patterns justify it; shard by tenant/workspace boundary, never by arbitrary job fields.

## Operating rules

- Keep API replicas disposable and migrations one-shot; never create schema at API startup.
- Treat task IDs, provider receipts and application events as idempotency keys.
- Keep external provider limits explicit; scale concurrency only within provider agreements.
- Maintain per-tenant quotas and noisy-neighbor protections.
- Roll out schema/index changes online, measure them, and keep reversible migrations.
- Do not claim million-user readiness until the managed infrastructure, failure drills and load evidence exist.
