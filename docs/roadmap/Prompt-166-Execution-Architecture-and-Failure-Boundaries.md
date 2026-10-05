# Prompt 166 Execution Architecture and Failure Boundaries

HTTP routes use one SQLAlchemy session per request and commit at endpoint boundaries. Core application, interview, audit, and in-app notification writes are database transaction work. Resume files and database rows cross a filesystem/database boundary. Email, OAuth, job-board calls, and SMTP are external side effects.

Background work is primarily a local database polling worker with task states, leases, attempts, retry delay, and terminal failure. Redis/Celery definitions exist but are not proven active. Frontend requests are asynchronous and rely on API responses; no exactly-once client/network guarantee exists.
