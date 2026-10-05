# Prompt 169 — File and Artifact Reconciliation

Resume objects are stored beneath the configured runtime upload directory, normally `.runtime/uploads`, using generated storage keys and encrypted content. The database metadata is the reference point. The diagnostic checks referenced resume metadata for object existence without reading resume contents or exposing personal data.

The diagnostic does not recursively enumerate the entire directory, delete files, infer that an unreferenced file is disposable, or validate malware/parser safety. A file that has no visible database reference may be a pending upload, backup, quarantine item, or historical artifact. It requires an inventory and retention policy before action.

The existing deletion path can commit database state before filesystem unlink succeeds. This creates a known reconciliation gap and is recorded in `SEC-160-01`. Prompt 169 supplies detection and repair boundaries; it does not change deletion ordering or claim durable cleanup.
