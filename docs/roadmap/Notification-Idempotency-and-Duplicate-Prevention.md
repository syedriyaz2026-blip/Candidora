# Notification Idempotency and Duplicate Prevention

`notify()` derives a deterministic dedupe key from recipient, category, title, body, and link and returns an existing notification when found. Delivery channels have a database uniqueness constraint per notification/channel. Application, interview completion, and email sending have additional idempotency or compare-and-set guards.

Confirmed limitation: notification dedupe is read-before-insert without a unique constraint on `(user_id, dedupe_key)`, so concurrent identical calls can race. A safe migration requires a read-only duplicate diagnostic first; no constraint was added in this prompt.

Provider timeout ambiguity is intentionally not retried automatically for email. Exactly-once external delivery is not claimed.
