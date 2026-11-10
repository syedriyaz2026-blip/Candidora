# Startup application security standard

Use this as the baseline from the first commit through production. Security
controls require both implementation and evidence; a feature existing in code
is not proof that it is configured or tested.

## Protect

- Identity: passwords, MFA seeds, recovery codes, sessions, OAuth grants,
  reset links, API keys, and signing keys.
- Customer data: profiles, resumes, payroll, financial data, employee data,
  communication content, audit records, and deletion evidence.
- Authorization boundaries: tenant, organization, agency, department, record,
  and operation-level permissions.
- Availability: databases, queues, storage, backups, rate limits, and recovery
  credentials.
- Supply chain: source code, CI tokens, dependencies, container images, build
  artifacts, and deployment configuration.

## Required application controls

1. Authenticate every protected request with short-lived, purpose-bound tokens
   or server-side sessions. Store browser sessions only in Secure, HttpOnly,
   SameSite cookies and use CSRF protection.
2. Hash passwords with Argon2id/bcrypt, use a breached-password policy, throttle
   authentication, require MFA for privileged accounts, and revoke all sessions
   after password reset or account disablement.
3. Enforce RBAC and object-level authorization in backend code. Check tenant,
   ownership, scope, state transition, and separation-of-duties rules on every
   sensitive operation.
4. Validate input with strict schemas, parameterize all queries, allow-list
   outbound URLs, cap request sizes/timeouts, and return filtered responses.
5. Encrypt secrets and highly sensitive fields at rest, use TLS in transit,
   rotate keys, and never log credentials, tokens, or full personal records.
6. Store uploads privately with generated keys, extension/content validation,
   size limits, malware scanning, authorization on download, retention rules,
   and audit events.
7. Apply CSP, secure headers, output encoding, safe HTML handling, dependency
   scanning, and no sensitive browser storage. Frontend checks are UX only.
8. Make critical writes idempotent and transactionally safe; use constraints and
   concurrency controls for money, approvals, roles, and state transitions.

## Preserve as engineering evidence

- Architecture, data-flow diagrams, threat models, data classification, and API
  inventory.
- Roles, permissions, scopes, MFA policy, access reviews, and role-change audit
  history.
- Migrations, schema constraints, backup manifests, restore-test results, and
  retention/deletion evidence.
- Secret names, owners, rotation/revocation dates, and vault access policy—never
  secret values.
- CI results for tests, SAST, SCA, secret scanning, container scans, SBOMs,
  migrations, and release approvals.
- Authentication events, denied access, administrative changes, exports,
  deletions, suspicious activity, deployment events, and incident evidence.
- Release artifacts, checksums, approvals, rollback instructions, RTO/RPO,
  incident runbooks, vendor assessments, licenses, and penetration-test reports.

## Release gates

Block release for unresolved critical/high vulnerabilities, failing migrations,
failed restore tests, exposed secrets, missing privileged MFA, broken tenant
isolation, unreviewed permission changes, or unverified production backups.

## Review cadence

- Every change: code review, automated tests, dependency and secret scans.
- Every release: access review, migration/rollback review, threat-model delta,
  backup verification, and security regression tests.
- Monthly: privileged-access and dependency review.
- Quarterly: restore drill, incident exercise, key/secret rotation review, and
  external vulnerability assessment.
- Annually and after major changes: penetration test, privacy/compliance review,
  architecture and data-retention review.
