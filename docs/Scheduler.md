# Scheduler and workers

Production runs `celery -A workers.celery_app:app worker --loglevel=INFO` and `python -m scheduler.service` as separate services. Redis is the broker; MySQL is the durable source of task/run status. The scheduler polls every 10 seconds. Daily schedules have independent hour, minute, timezone and enabled state. Timezone conversion uses zoneinfo and handles DST by conversion to real UTC instants.

`tick()` locks due schedules and updates the next occurrence. Run creation locks the role and reuses an existing active run, avoiding duplicate Run Now/scheduled work. One missed schedule occurrence is caught up; an offline week does not create seven simultaneous runs.

Tasks transition PENDING → DISPATCHED → RUNNING → COMPLETED. Errors transition to RETRY with exponential delay (30 × 2^attempt seconds, capped at one hour), then DEAD after the configured attempt budget. Failures remain in run logs and notifications. Outbox dispatch is retried when Redis is unavailable. Lease recovery handles worker interruption.

Discovery normalizes/deduplicates sources, computes matching estimates, filters and shortlists. Semi/automatic mode prepares manual-source applications for human review. It does not mark them APPLIED. Restricted sources return NOT_SUPPORTED in the run log.

Source hourly/daily request quotas, role daily processed-job quotas, application recording limits and email send limits use atomic database counters. A provider limit/error is recorded and handled with bounded retries; there is no proxy rotation or bypass.

SMTP connects/authenticates before marking SENDING. Any uncertain failure after send begins becomes ACTION_REQUIRED. An expired lease while SENDING is not retried automatically; inspect the provider before deciding to send a new message.

Local Windows fallback: `python -m workers.runner` plus `python -m scheduler.service --local`. These are separate processes but use direct database polling without Redis/Celery transport. UI health reflects Redis as unavailable in that mode.

## Role-linked outreach drafts

Enable **Prepare outreach drafts** in a role, choose its template/provider and daily draft limit, and save a business contact with that company's name and provenance. Discovery prepares at most one draft per matching job and selected contact, with duplicate protection across runs. A draft is not authorized, queued, or sent. Review it in Email outreach, verify the contact and connect the provider before authorizing delivery. No contact at that company means no draft; the worker never guesses an address.
