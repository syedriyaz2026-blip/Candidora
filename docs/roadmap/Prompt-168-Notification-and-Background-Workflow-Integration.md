# Prompt 168 Notification and Background Workflow Integration

Business handlers create in-app notifications transactionally in inspected paths. Worker tasks claim conditionally, lease, retry with bounded attempts, and expose terminal failure. Email uses consent/authorization, compare-and-set claiming, provider acceptance versus ambiguous state, and no automatic resend after uncertainty.

No real email was sent. Redis/Celery and live provider delivery remain unverified; notification dedupe is not database-atomic under concurrency.
