# Document Storage and Integrity Report

Files are written under the configured storage directory using generated keys and encrypted text. A successful upload creates the resume row, parse attempt, audit event, and first version hash in one database transaction. If the database transaction fails after the file write, the upload path removes the newly written file.

Reparse creates a new version hash and preserves the prior parsed version. Download decrypts the stored file and returns it as an attachment. Deletion commits the database deletion before unlinking the file; an unlink failure can therefore leave an orphan, and no reconciliation job currently exists. This is a verified medium-priority operational gap.
