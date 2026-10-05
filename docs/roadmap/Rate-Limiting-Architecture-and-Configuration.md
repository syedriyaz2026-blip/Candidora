# Rate Limiting Architecture and Configuration

There is no general middleware rate limiter. Authentication uses the `auth_attempts` table keyed by a SHA-256 of `request.client.host`; user/provider operations use the `usage_quotas` table and atomic conditional increments. Limits are configured through role/source settings and application settings such as upload and email limits.

The controls are database-backed but endpoint-specific. They are not a shared token-bucket service, do not emit a calculated `Retry-After`, and do not provide a separate distributed ingress policy. Adding Redis or a new limiter was not justified by local evidence and would require deployment approval.
