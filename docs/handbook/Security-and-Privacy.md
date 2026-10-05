# Security and Privacy

Verified local controls include Argon2 password hashing, signed sessions, CSRF protection, origin checks, request-size limits, ownership checks, agency membership checks, admin guards, encrypted resume storage, validation redaction, sanitized request/error logs, audit records, and export/delete paths. Resume and application access is tenant/owner scoped in backend routes.

The system does not currently provide verified MFA, SSO, malware scanning, OCR, centralized secret management, retention policy enforcement, backup lifecycle, or production key rotation. SMTP/OAuth/provider delivery is optional and unverified. Do not treat local tests as a security certification or legal-compliance determination. Suspected exposure procedures are in `docs/handbook/Incident-Response.md` and the operational runbooks.
