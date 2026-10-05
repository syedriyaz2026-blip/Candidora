# Scalability Test Plan

Run only in an isolated environment with synthetic data and an explicit stop owner.

| Stage | Dataset | Concurrency | Measures | Stop conditions |
|---|---|---:|---|---|
| Smoke | 10 users, 100 jobs, 20 applications | 1 | correctness, p50/p95, errors | Any data leak or failed invariant |
| Representative | 100 users, 5,000 jobs, 1,000 applications | 5–10 | API latency, query count, DB pool, memory | 5xx, pool exhaustion, rising task age |
| Bounded high | 500 users, 25,000 jobs, 5,000 applications | 20–50 | throughput, p95/p99, worker age, storage | sustained errors/resource limits |
| Recovery | synthetic queued tasks and provider timeouts | 1–5 | retry, lease, duplicate side effects | duplicate or lost state |

Measure health, job search, dashboard, resume parsing, application submit, agency pipeline, interview lists, and notification processing. Do not contact external providers. Acceptance thresholds must be agreed after the smoke baseline; no capacity claim is made now.
