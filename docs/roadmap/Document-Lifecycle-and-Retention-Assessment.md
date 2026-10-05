# Document Lifecycle and Retention Assessment

Current lifecycle states are represented by active/archived resume metadata, parse attempts, and immutable version rows. Candidates can archive/update and delete resumes; deletion removes the database row and then attempts to unlink encrypted storage.

There is no scheduled retention worker, legal hold, soft-delete recovery window, secure purge verification, or tenant-level retention policy. Production data retention and deletion requirements remain open.

Account and resume deletion now create a non-user-owned cleanup record in the same database transaction as the row deletion. The worker processes those records with idempotent storage removal, bounded retries, and explicit retry/dead states, so deleting an account cannot cascade away the cleanup intent. The read-only `scripts/reconcile_storage.py --json` diagnostic compares local or S3-compatible objects with resume and pending-cleanup references and reports missing/orphaned keys without deleting data. The read-only `scripts/retention_report.py --json` command evaluates account and resume eligibility using each account's configured retention period without deleting data. Scheduled enforcement, legal holds, and secure purge verification remain open. An in-memory retry or a post-commit best-effort loop would risk losing cleanup intent and is not used.
