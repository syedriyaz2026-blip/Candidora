# Incident Response

Use `docs/roadmap/Incident-Response-Runbooks.md` as the detailed source for frontend/backend outage, database, authentication, resume, worker, notification, provider, storage, deployment, and data-exposure incidents.

First record time, component, recent change, request/task ID, and symptoms. Preserve sanitized logs and audit evidence. Check liveness/readiness and local process/port state. Do not print secrets, reset databases, resend uncertain email, delete evidence, or rotate credentials without authorization. Escalate to the designated application owner, database owner, security/data-protection owner, or release owner; these names are not yet assigned in the repository.
