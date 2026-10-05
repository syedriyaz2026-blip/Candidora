# Performance and Reliability Results

**Date:** 2026-10-04  
**Environment:** Local Windows development services; no production load target supplied.

## Observed checks

| Check | Result |
|---|---|
| API health | PASS, HTTP 200 locally |
| Frontend production build | PASS |
| Backend SQLite suite | Previously passed; focused current regressions passed |
| Isolated MySQL suite | Previously/currently evidenced: 85 passed, one warning |
| Frontend tests/typecheck | PASS: 7 tests, typecheck passed |
| Dependency audits | PASS: no known vulnerabilities reported by configured commands |
| Docker Compose config | PASS: configuration rendered |
| Redis/Celery queue behavior | NOT RUN; Redis is not listening locally |
| Bounded load test | NOT RUN; no isolated load environment or approved targets supplied |

## Source-level observations

- Lists use pagination in the main API surfaces and scale indexes exist in migrations.
- Dashboard/report endpoints use aggregate projections in the documented design.
- Resume parsing is synchronous and bounded by request/file limits; hostile-document isolation is not active.
- Frontend routes are lazy loaded; the current production bundle reports 2,189 transformed modules.
- DB pool and timeout settings are configurable, but multi-replica capacity has not been measured.

## Reliability gaps

- No measured p95/p99 latency, error-rate, queue-age, memory, CPU, connection, or recovery targets exist for this deployment.
- No broker restart, worker termination, DB restart, poison task, or retry-exhaustion drill was run in this phase.
- No backup restore or rollback rehearsal was run.

## Recommended bounded workload

Before staging approval, define a synthetic tenant dataset and measure job search, matching, applications, agency pipeline, dashboard, notification listing, resume metadata, and worker claim latency. Record p50/p95/p99, error rate, queue age, DB connections, CPU/memory, and recovery time. Do not run this against the application database.

