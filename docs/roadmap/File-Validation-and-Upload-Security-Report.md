# File Validation and Upload Security Report

The upload path enforces the configured byte limit, normalizes path-like filenames, rejects unsupported suffixes, rejects malformed PDFs, rejects encrypted PDFs and PDFs over 30 pages, limits DOCX expanded ZIP size to 25,000,000 bytes, and caps extracted text at 100,000 characters. Request middleware also rejects oversized request bodies.

The client supplied MIME type is not trusted. The parser validates the file structure needed for the selected format. Filenames are metadata only; generated storage keys prevent traversal through the storage path.

Residual gaps are content-type signature policy beyond parser validation, archive entry-count/compression-ratio limits, and an independent malware scan before availability. These require a deliberate dependency and operational design.
