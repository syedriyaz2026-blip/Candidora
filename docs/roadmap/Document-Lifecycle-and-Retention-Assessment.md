# Document Lifecycle and Retention Assessment

Current lifecycle states are represented by active/archived resume metadata, parse attempts, and immutable version rows. Candidates can archive/update and delete resumes; deletion removes the database row and then attempts to unlink encrypted storage.

There is no scheduled retention worker, legal hold, soft-delete recovery window, secure purge verification, orphan scan, or tenant-level retention policy. Production data retention and deletion requirements remain open.
