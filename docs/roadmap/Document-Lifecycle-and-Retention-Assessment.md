# Document Lifecycle and Retention Assessment

Current lifecycle states are represented by active/archived resume metadata, parse attempts, and immutable version rows. Candidates can archive/update and delete resumes; deletion removes the database row and then attempts to unlink encrypted storage.

There is no scheduled retention worker, legal hold, soft-delete recovery window, secure purge verification, orphan scan, or tenant-level retention policy. Production data retention and deletion requirements remain open.

The current account and resume deletion flow is intentionally conservative but is not yet a durable cleanup workflow: database rows are committed before encrypted object-storage keys are removed. A storage failure can therefore leave an orphaned object even though the user-facing deletion succeeded. The safe follow-up is a non-user-owned cleanup record or outbox that stores the storage key and deletion reason, is created in the same database transaction as the row deletion, and is retried by a worker with idempotent removal and observable failure states. The worker must also support a reconciliation scan for objects that have no database reference. Retrofitting this with an in-memory retry or a post-commit best-effort loop would risk losing cleanup intent and is not acceptable for production deletion guarantees.
