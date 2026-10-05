# Prompt 166 Notification and External Side-Effect Consistency

In-app notifications are created inside business transactions in inspected paths. Email delivery is separate, uses explicit consent/authorization, claims messages with compare-and-set, records provider acceptance as `SENT`, and records ambiguous outcomes as `ACTION_REQUIRED`. No real messages were sent.

Notification dedupe is application-checked without database-atomic uniqueness. Provider acceptance does not prove delivery, and provider timeout reconciliation is not implemented.
