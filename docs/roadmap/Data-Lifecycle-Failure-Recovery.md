# Data Lifecycle Failure Recovery

Upload has a compensating unlink when metadata persistence fails. Resume/account deletion commits database changes before filesystem unlink, so a filesystem failure can create an orphan without a retryable cleanup record. Inline account export does not leave a documented temporary artifact, but a mid-response failure has no resumable export state.

Repeated deletion is not a documented idempotent API state: after successful deletion, the account is inaccessible. No repair or cleanup queue was introduced without an approved lifecycle policy. Provider-held copies and backup copies are outside the application's deletion transaction.
