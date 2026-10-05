# API Abuse Observability and Alerting

Request logs include a generated request ID, route, status, and duration without request bodies or credentials. Task state, quota failures, authentication attempt rows, and provider error fields provide local evidence.

Centralized metrics and alerts for 429 rates, failed authentication patterns, queue age, provider failures, database pool saturation, and parser resource pressure are not configured. Recommended metrics must avoid raw emails, tokens, resume content, and attacker-controlled high-cardinality labels.
