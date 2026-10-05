# Prompt 166 Idempotency and Retry Safety Assessment

Protected operations include unique candidate/job applications, interview completion keys/status guards, email compare-and-set claiming, schedule upsert, workflow/task idempotency, bounded task attempts, and ambiguous-email `ACTION_REQUIRED` handling. Provider delivery remains at-least-once/ambiguous rather than exactly-once.

Open risks are notification dedupe races, concurrent status updates, filesystem cleanup retries, and external provider reconciliation. No new idempotency key was added without an API requirement.
