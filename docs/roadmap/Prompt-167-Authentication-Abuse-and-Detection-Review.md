# Prompt 167 Authentication Abuse and Detection Review

Login and registration use a database-backed 20-attempt/15-minute throttle keyed from the direct socket peer. Unknown-user login uses a dummy password hash and a generic invalid-credentials response. Forwarded headers are not trusted. Raw passwords/tokens are excluded from request logs and validation responses.

Detection is local state only: no centralized alerting, IP reputation, account-risk scoring, recovery abuse flow, or failed-auth durable security-event model is verified. No high-volume attack simulation was run.
