# Resume Processing Security Assessment

Processing is synchronous and bounded by upload size, PDF page count, DOCX expansion size, and extracted text length. Parser exceptions are converted to generic client-facing 422 responses. The parsed result marks OCR as `not-configured` when no text is available and requires human review of extracted fields.

No OCR engine is configured. Image-only/scanned documents are rejected as unreadable rather than silently processed. No temporary upload files are created by the application path; parsing operates from memory.

Residual risks include parser dependency vulnerabilities, CPU/memory pressure from adversarial structured documents, and the absence of sandboxing or malware scanning. Dependency review and production isolation remain required.
