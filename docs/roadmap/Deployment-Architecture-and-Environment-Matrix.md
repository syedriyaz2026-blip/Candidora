# Deployment Architecture and Environment Matrix

```mermaid
flowchart LR
  Browser[React/Vite or Nginx frontend] --> API[FastAPI/Uvicorn]
  API --> DB[(SQLite local or MySQL Compose/target)]
  API --> Files[Persistent encrypted uploads]
  LocalWorker[DB polling worker] --> DB
  Scheduler[Local scheduler] --> DB
  Redis[Optional Redis] --> Celery[Optional Celery worker]
  API -. optional .-> Redis
```

| Environment | Verified components | Status |
|---|---|---|
| Local Windows | API 8177, frontend 5177, MySQL 13367, polling worker/scheduler | Available and previously smoke-tested |
| Isolated tests | SQLite fixtures; guarded MySQL helper target `jobagent_test` | Functional evidence; sequential fixture use required |
| Compose | MySQL, Redis, migration, API, Celery, scheduler, frontend definitions | `docker compose config` passes; services not started |
| Staging | No target or credentials supplied | Unverified |
| Production | No authorized target supplied | Not deployed/unverified |

Backend image runs as non-root user `jobagent`; frontend uses unprivileged Nginx. Compose persists MySQL/Redis/uploads and gates API on migration. API health is liveness; `/api/ready` is dependency readiness in current source. Redis/Celery, monitoring, ingress, backup, and rollback execution remain unverified.
