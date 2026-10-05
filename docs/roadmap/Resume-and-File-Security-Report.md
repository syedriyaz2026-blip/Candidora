# Resume and File Security Report

`backend/api/resources.py` validates upload size/type, parses supported content, stores encrypted content under generated storage keys, and checks ownership for listing, patching, download, reparse, and deletion. `tests/test_api.py` and `tests/test_extended_api.py` cover valid uploads, malformed/unsupported files, typed parsed fields, size limits including chunked requests, ownership, download, deletion, and cross-tenant denial.

Filenames do not become storage paths; the stored key is generated. Parser exceptions are converted to safe API errors and request logs do not include document bodies. Malware scanning, OCR, sandbox parsing, retention policy enforcement, and a broad adversarial document corpus are absent or unverified. These are residual risks and require a deployment/product decision before production claims.
