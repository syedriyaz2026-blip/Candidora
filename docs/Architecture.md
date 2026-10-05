# Architecture

The React SPA talks only to `/api` through Vite in development or Nginx in Docker. FastAPI authenticates requests and enforces tenant ownership. SQLAlchemy persists business state in MySQL. No browser credential is returned after saving.

```mermaid
flowchart LR
 UI[React workspace] --> API[FastAPI]
 API --> DB[(MySQL)]
 Scheduler[Independent scheduler] --> DB
 Scheduler --> Redis[(Redis broker)]
 Redis --> Worker[Celery workers]
 Worker --> DB
 Worker --> Boards[Public job board APIs]
 Worker --> SMTP[Authorized SMTP delivery]
```

`backend/api` contains transport and validation. `services.py` owns deduplication, matching orchestration, applications, quotas, and notifications. `matching.py` is a deterministic estimate engine. `resume_parser.py` extracts structured fields; unrecognized/uncertain fields stay reviewable. `adapters.py` describes source capabilities explicitly. `emailer.py` handles bounded template substitution and SMTP acceptance.

The API writes a `worker_jobs` outbox record in the same transaction as a run/email. Scheduler dispatch transitions PENDING/RETRY to DISPATCHED and gives it a lease, then enqueues a Celery task. A worker claims by conditional update; duplicate delivery cannot claim an active/completed record. Lease recovery requeues safe work. SMTP in-flight recovery requires human review because external send acceptance can be ambiguous.

Windows local development may run `python -m workers.runner` and `python -m scheduler.service --local` as separate processes without Redis. This is a development execution mode; it does not claim broker health.

External APIs and sends are never invoked from demo seeding. Some list endpoints remain intentionally bounded and should be cursor-paginated before very large tenant datasets are enabled.

## Scale posture

The API is safe to replicate because sessions, ownership, task state and audit records live in the database. MySQL pooling is configurable per replica, hot tenant/list indexes are migration-managed, and the frontend loads workspace routes on demand. The dashboard and company reports use bounded aggregate projections to reduce per-request memory pressure. A 1-million-user deployment still requires managed MySQL/Redis, object storage, WAF/distributed rate limits, provider-specific worker pools, observability, archival/retention and load/failure evidence; see [Scaling](Scaling.md).
