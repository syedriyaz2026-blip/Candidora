# System Architecture

```mermaid
flowchart LR
  Browser[React/Vite browser] -->|HTTP JSON + cookies| API[FastAPI API]
  API --> ORM[SQLAlchemy]
  ORM --> DB[(SQLite local or MySQL)]
  API --> Files[Encrypted resume files]
  API --> Poller[Local DB polling worker]
  Poller --> DB
  Scheduler[Local scheduler] --> DB
  API -. optional configured .-> Redis[(Redis broker)]
  Redis -. optional .-> Celery[Celery worker]
  API -. optional .-> Providers[SMTP/OAuth/job adapters]
```

The active local path uses direct database polling (`workers.runner`) and `scheduler.service --local`. Docker defines MySQL, Redis, Celery, scheduler, API, and frontend services, but the broker path is not locally verified as operational. The API is assembled in `backend/main.py` from auth, resource, jobs, agency, outreach, and operations routers. `backend/models.py` defines the SQLAlchemy entities; Alembic migrations are under `migrations/`.

Authentication uses signed session cookies, CSRF headers, password hashing, and optional OAuth state/PKCE. Ownership and agency membership are enforced in backend dependencies. Resume content is encrypted at rest using the configured key. Matching is deterministic/configurable in the backend. Logs are local JSON request records; centralized monitoring is unavailable.
