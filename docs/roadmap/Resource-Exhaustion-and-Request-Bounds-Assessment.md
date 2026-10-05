# Resource Exhaustion and Request Bounds Assessment

Request bodies are bounded by middleware, uploads are capped at the configured 8 MiB default, PDF pages are capped at 30, DOCX expansion at 25,000,000 bytes, extracted text at 100,000 characters, and list endpoints enforce bounded page sizes. Parser processing is in-memory and has no explicit wall-clock timeout or per-user storage quota.

Application, source, email, search, and draft operations use database-backed quotas. No batch upload endpoint was found. Repeated reparse requests, storage growth, and CPU concurrency remain operational gaps requiring measured limits rather than arbitrary caps.
