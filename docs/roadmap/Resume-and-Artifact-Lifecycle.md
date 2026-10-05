# Resume and Artifact Lifecycle

The lifecycle is: bounded upload, parser validation, encrypted generated-key storage, parsed JSON/version creation, matching references, ownership-checked download/reparse, archive/update, and explicit delete. Parsing is in-memory; no application-created temporary parser files were found.

Database deletion and file unlink are separate operations. Reparse preserves version rows, and deleting the resume removes its metadata/version cascade, but failed unlink can leave an orphan. Malware scanning, OCR, secure destruction, retention cleanup, and reconciliation are not implemented.
