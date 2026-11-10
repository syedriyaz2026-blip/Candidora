# Security control register

This register is the release gate for the application. A control is not
complete until its implementation and evidence are both present.

## Implemented in this repository

- Passwords are hashed with `pwdlib` and never returned by API serializers.
- Cookie-based sessions use `HttpOnly`, `SameSite=Strict`, CSRF tokens,
  absolute expiry, idle expiry, and server-side revocation.
- MFA secrets are encrypted at rest and backup codes are stored as hashes.
- Recovery, verification, MFA, and download JWTs have separate audiences,
  required claims, expiry, and purpose validation.
- Backend RBAC and object ownership checks protect privileged operations.
- CORS is restricted to the configured frontend origin.
- Request size limits, security headers, upload scanning, and audit events are
  enabled.
- CI runs tests, formatting, dependency audits, migrations, frontend builds,
  and browser tests.

## Required before production approval

These require deployment/account evidence and cannot be completed by source
changes alone:

1. Store production secrets in a managed vault and record rotation evidence.
2. Use private database and Redis networks; expose only HTTPS through a WAF or
   load balancer.
3. Enable branch protection, required reviews, MFA, secret scanning, and
   dependency alerts on the Git host.
4. Configure encrypted automated backups, off-site copy, point-in-time
   recovery where supported, and a successful restore drill.
5. Configure centralized immutable audit-log storage and security alerts.
6. Complete an external penetration test and remediate all critical/high
   findings before release.
7. Record RTO/RPO, incident contacts, retention periods, privacy notices, and
   applicable DPDP/GDPR assessments.

See `docs/Deployment.md`, `docs/Security.md`, and the incident-response
documentation for operational procedures.

The full development and preservation standard is in
`SECURITY/STARTUP-APPLICATION-SECURITY-STANDARD.md`.
