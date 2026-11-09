# Production Security Verification

**Date:** 2026-10-04  
**Scope:** Source/configuration review and safe local tests. This is not a penetration test or certification.

## Verified controls

- Argon2 password hashing and generic login failure responses are implemented.
- JWT sessions are HTTP-only, SameSite strict, expiring, and revocable in the database.
- Authenticated mutations require a CSRF token and exact origin validation.
- CORS is limited to the configured frontend origin.
- Signup does not accept `is_admin`; Super Admin checks are backend-enforced.
- Ownership filters and agency membership checks exist across the protected resource APIs.
- Multiple-agency membership selection now has deterministic ordering by creation time and ID.
- Resume originals use random storage keys and encrypted storage; download/delete routes check ownership.
- Nginx sets CSP, frame denial, content-type, and referrer headers.
- Dependency checks reported no known vulnerabilities: `pip-audit -r requirements.lock --disable-pip` and `npm audit --omit=dev --audit-level=high`.

## Unverified or incomplete controls

- Production secret management and rotation are not configured in this workspace.
- The local `.env` is development configuration; its values were not printed in this report.
- Account recovery, verified email, MFA/SSO, and distributed ingress rate limiting are implemented locally but are not verified as production controls.
- Local malware scanning/quarantine gates and EICAR regression coverage are implemented for resume, employee, statutory, vendor, and bulk document uploads. OCR and isolated hostile-document parsing remain unavailable.
- Live Redis/Celery, provider delivery, backup encryption/key recovery, and independent security review are unverified.
- Full adversarial cross-tenant matrix remains incomplete even though focused role and ownership tests pass.

## Required production checks

1. Load deployment secrets through an approved secret manager and rotate any local development credentials before deployment.
2. Set `APP_ENV=production`, `COOKIE_SECURE=true`, an exact HTTPS `FRONTEND_ORIGIN`, MySQL, TLS SMTP, and private DB/Redis endpoints.
3. Use separate migration and runtime database principals.
4. Add WAF/ingress request limits and distributed rate limiting.
5. Execute direct API cross-tenant tests for all sensitive resource families.
6. Complete recovery, backup/key, monitoring, and incident-response drills.

