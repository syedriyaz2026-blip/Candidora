# Data Consistency Diagnostic Results

The audit used read-only source inspection and synthetic test fixtures. It did not query or modify active application records. The repository currently has no approved standalone reconciliation command for missing resume files, orphaned relationship rows, duplicate notifications, stale resume versions, or invalid status combinations.

Required future diagnostic: a read-only, explicitly selected database command that reports counts and safe IDs only, including resume metadata whose generated storage key is missing. It must never auto-repair or delete records.
