# Application Threat Model

## Architecture and trust boundaries

The browser crosses into the FastAPI API over cookie-authenticated HTTP. The API crosses into SQLite/MySQL, encrypted resume storage, the local polling worker/scheduler, optional Redis/Celery, and optional SMTP/OAuth/job providers. Admin and agency routes are higher-trust boundaries; uploaded resumes and provider responses are untrusted input.

## Protected assets

Passwords, session cookies/CSRF values, profiles, resumes and extracted content, applications, interviews/reports, agency membership and jobs, audit records, provider credentials, encryption keys, and database contents.

## Existing controls

`backend/security.py` provides Argon2 hashing, signed issuer/audience/expiry-checked sessions, revocation checks, CSRF checks for mutations, role dependencies, ownership queries, deterministic agency membership, and audit helpers. `backend/main.py` enforces origin/request-size checks, security headers, validation redaction, and sanitized unexpected-error messages. Resume storage is encrypted and file access is ownership-checked in `backend/api/resources.py`.

## Threat assessment

| Threat | Evidence/status | Current control | Residual action |
|---|---|---|---|
| Cross-tenant object access | Tested denial for resumes/jobs/applications; full matrix incomplete | Ownership and agency checks | Complete all protected-resource matrix |
| Session theft/forgery | Signed, expiring, revocable cookies tested | HttpOnly, SameSite, CSRF | Production HTTPS/key rotation evidence |
| Malicious upload/parser abuse | Bounds and malformed cases partly tested | Size/type validation, encrypted storage | Malware/sandbox decision and adversarial corpus |
| SQL/injection input | ORM and validation paths reviewed; negative search tests pass | Parameterized SQLAlchemy queries | Continue contract/security tests |
| SSRF/provider URL abuse | Provider adapters reviewed; full network sandbox not run | Adapter-specific behavior | Isolated URL policy tests |
| Secret/log disclosure | Response/log redaction tests pass | No request bodies; filtered public fields | Central log review before production |
| DoS/expensive work | Upload cap and pagination limits exist | Bounded request paths | Load/resource benchmark |
| Privilege escalation | Candidate/admin and agency boundaries tested | Server-side dependencies | Full manager/recruiter/membership-removal matrix |

No confirmed exploitable vulnerability was found in this review scope. Production controls, centralized monitoring, malware scanning, MFA/SSO, backup/restore, and live provider security remain unverified.
