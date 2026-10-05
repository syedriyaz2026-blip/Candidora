# Security model

- Argon2 password hashes; generic login errors; bounded login/registration attempts per client IP.
- Signed, expiring JWT in HTTP-only SameSite=Strict cookie, database-backed session revocation, CSRF token on authenticated mutations, exact origin checks and explicit CORS origin.
- User ownership verified on every resource and referenced role/resume/source/template/contact. Admin reporting requires `is_admin`; signup cannot set it.
- Fernet authenticated encryption for saved SMTP secrets, OAuth tokens/PKCE verifiers and original resume bytes. Encryption key and JWT key belong in deployment secret management. API serialization excludes ciphertext, OAuth state hashes, storage keys, password hashes and session CSRF values except the dedicated current-session response.
- No sensitive request bodies or provider exception payloads in logs. Validation errors exclude echoed input. SQL uses SQLAlchemy-bound expressions. Templates permit only an allowlist of substitutions, not code execution. React escapes descriptions and emails.
- Resume size/page/archive-expansion limits, random storage keys, download-as-attachment, no static exposure of uploads. DOCX/PDF extraction runs synchronously and should move to a hardened resource-limited parsing worker for large hostile public deployments.
- Fixed-origin public API fetches, no redirects and finite response limits; stored job URLs are links, not server fetch targets.
- Nginx sets content security policy, frame denial and content-type protections. Production requires HTTPS/secure cookies, MySQL and TLS SMTP. Put rate/request-size limits at the trusted ingress; do not expose the API directly to the public Internet.
- User-confirmed account deletion requires current password and exact confirmation text; export excludes connection secrets/session tokens. Individual resume deletion removes its encrypted file. Backups have separate operator retention policies.

Remaining production work includes recovery/reset email with verified addresses, MFA/SSO, key rotation tooling, malware scanning/sandboxed document parsing, distributed ingress rate limiting, hardened deployment-specific secrets/TLS/backups, load testing and independent security review. These are acceptance gaps, not claimed completed controls.

Demo credentials are random local development credentials. `.runtime` and `.env` must remain excluded from version control and build context. Keep the demo account off public production deployments.
