# Secure File Upload Architecture Assessment

## Scope

Prompt 155 reviewed the resume upload, reparse, download, delete, parser, storage, and authorization paths in the local repository.

## Verified controls

- Upload reads at most `max_upload_mb + 1` bytes; the configured default is 8 MiB.
- Filenames are reduced to a basename before metadata storage. Storage uses a generated UUID hex key, so user input is never used as a filesystem path.
- Supported parsing is PDF, DOCX, and UTF-8 TXT. Parser selection uses the normalized suffix and content parsing, not the client MIME type.
- Stored bytes are encrypted before writing to `.runtime/uploads`; database versions retain SHA-256 content hashes and parser version.
- Resume endpoints use candidate ownership checks. Cross-user download/delete/reparse access is rejected.
- Download responses use attachment disposition, `application/octet-stream`, and global no-store/nosniff headers.

## Boundary

There is no external antivirus, malware scanner, quarantine queue, OCR service, sandbox, or automated storage reconciliation job. Production readiness therefore remains partial for untrusted uploads.
