# Distributed Rate Limiting and Failure Behavior

The current application is protected by database counters for selected operations, but no Redis-backed or ingress-level distributed limiter is configured. Docker Redis/Celery definitions do not prove runtime availability. Database counter failure would fail the operation through the normal database error path; no global in-memory fallback or fail-closed policy exists.

A multi-instance deployment must add an approved trusted proxy and shared rate-limit design, define atomic expiry/failure behavior, and test it in isolated infrastructure. Local tests do not establish horizontal-scaling guarantees.
