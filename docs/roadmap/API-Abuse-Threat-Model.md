# API Abuse Threat Model

The highest-cost paths are authentication, resume parsing/reparse, provider/source tests, job discovery/import, matching, application submission, email drafts/delivery, exports, and background-task execution.

Existing controls include database-backed authentication attempt throttling, CSRF/origin checks, bounded request bodies, upload size and parser bounds, bounded pagination, per-user quotas, application uniqueness, interview idempotency, provider consent checks, and task attempt limits.

The main confirmed limitation is enforcement scope: authentication throttling and quotas are database-backed, but there is no general endpoint rate limiter, no trusted-proxy configuration, and no distributed ingress/WAF evidence. Multi-instance protection is therefore incomplete.
