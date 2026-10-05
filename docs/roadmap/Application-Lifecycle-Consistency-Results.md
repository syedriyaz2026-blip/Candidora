# Application Lifecycle Consistency Results

The implemented candidate path creates `SHORTLISTED`, submits only from `SHORTLISTED` or `INFO_REQUESTED`, records an application event, and sets `applied_at`. Interview endpoints enforce status-specific guards and completion idempotency. Agency decisions use application decision records and notifications.

Tests cover duplicate application creation, submission preparation, interview start/progress/complete/cancel, and agency review flows in synthetic fixtures. Concurrent transition ordering and a complete authoritative transition matrix were not established. Status history consistency is enforced by service behavior rather than database enum/check constraints.
