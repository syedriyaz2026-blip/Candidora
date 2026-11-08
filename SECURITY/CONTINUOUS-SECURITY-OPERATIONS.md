# Continuous security operations

Security is a recurring operating process, not a one-time code change.

## Every pull request

- Run unit, integration, authorization, migration, and frontend tests.
- Run secret scanning, SAST, dependency scanning, and formatting checks.
- Review authentication, authorization, tenant isolation, data exposure, and
  transaction changes.
- Reject credentials, tokens, customer data, debug endpoints, wildcard CORS,
  and privilege checks based on frontend state.

## Weekly automated checks

The scheduled GitHub security workflow runs secret scanning, Semgrep OWASP
rules, Python dependency auditing, and frontend dependency auditing. Review and
triage failures within one business day.

## Every release

- Confirm secure cookies, CSRF, JWT issuer/audience/expiry, MFA, idle timeout,
  logout revocation, password reset invalidation, and account lockout.
- Test user, manager, admin, and super-admin access against another tenant and
  another user's record.
- Verify no response contains passwords, tokens, API keys, encryption material,
  webhook secrets, or unnecessary personal data.
- Run migration checks, backup checksum verification, and rollback rehearsal.

## Monthly

- Review privileged accounts, roles, permissions, admin scopes, inactive users,
  sessions, OAuth grants, webhook destinations, and cloud IAM.
- Rotate secrets according to policy and revoke unused credentials.
- Review high/critical dependency advisories and container image findings.
- Inspect failed logins, lockouts, denied authorization events, exports, and
  unusual data access.

## Quarterly

- Perform an encrypted backup restore drill and record RPO/RTO results.
- Run DAST/API security tests and tenant-isolation regression tests.
- Review WAF, firewall, TLS, DNS, database, Redis, object-storage, and CI/CD
  permissions.
- Exercise incident response: contain, revoke, preserve evidence, restore,
  notify, patch, and document lessons learned.

## Cloud security baseline

- Use a separate production account/project and least-privilege service roles.
- Keep database, Redis, object storage, and internal workers private.
- Permit inbound traffic only through HTTPS/WAF/load-balancer boundaries.
- Require MFA for operators, short-lived deployment credentials, audit trails,
  key rotation, encrypted backups, and alerts for IAM/network changes.
- Prefer a managed vault with workload identity for production secrets.

## Evidence to preserve

Keep scan results, access reviews, backup manifests, restore logs, release
approvals, migration history, incident records, penetration-test reports, and
cloud configuration snapshots. Never preserve secret values in evidence.
