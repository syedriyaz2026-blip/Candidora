# External Provider Abuse Protection

Source/provider calls use ownership checks, source-specific hourly/daily quotas, bounded response reads, and explicit adapter support. Email uses consent, authorization, provider connection checks, task attempt limits, and ambiguous-send protection. OAuth start has a user quota.

No circuit breaker, shared provider rate limiter, live provider sandbox, or provider-specific delivery guarantee was verified. No external provider was contacted during this audit.
