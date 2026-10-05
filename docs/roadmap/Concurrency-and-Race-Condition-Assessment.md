# Concurrency and Race Condition Assessment

Existing protections include database uniqueness for applications (`user_id, job_id`), interview sessions (`application_id, round_id`), offers, reports, agency membership, jobs, and schedules. Interview completion has an idempotency key and status guard. Notification deduplication is currently a read-before-insert check without a matching database unique constraint, so concurrent identical notifications can race.

Application and interview status updates use read/check/write behavior without optimistic version columns or conditional updates. Concurrent valid requests can therefore resolve by last commit. SQLite tests cannot establish MySQL lock behavior; no live concurrent production workload was run.

Priority: add isolated MySQL concurrency tests and choose the smallest control for each confirmed business invariant before adding constraints or migrations.
