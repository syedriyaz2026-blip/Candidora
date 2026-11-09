# Security Findings Register

| ID | Severity | Finding | Evidence | Status / release decision |
|---|---|---|---|---|
| SEC-148-01 | P1 | Full object-level role/tenant matrix is incomplete | `tests/test_api.py`, `tests/test_marketplace.py`, `backend/security.py` | Partially verified; release evidence gate remains open |
| SEC-148-02 | P1 | Malware scanning/sandbox/OCR is absent or unverified | `backend/api/resources.py`, roadmap 131 | Confirmed limitation; product/deployment decision required |
| SEC-148-03 | P1 | MFA, SSO, and recovery are not implemented | `backend/api/auth.py`, Production Security report | Confirmed feature gap; do not claim account-recovery assurance |
| SEC-148-04 | P1 | Production secret rotation/central management is unverified | `backend/config.py`, `.env`/Compose configuration | Environment blocker; no rotation performed |
| SEC-148-05 | P1 | Backup/restore and centralized security monitoring are unverified | Operational and backup reports | Release-blocking operational gap |
| SEC-155-01 | P1 | Malware scanning, quarantine, OCR, and parser sandbox are absent | `backend/resume_parser.py`, `backend/api/resources.py`, `Malware-Scanning-and-Quarantine-Readiness.md` | Confirmed limitation; production upload gate remains open |
| SEC-155-02 | P2 | Storage deletion can leave an orphan if unlink fails after DB commit | `backend/api/resources.py`, `Document-Storage-and-Integrity-Report.md` | Remediation required; no destructive cleanup performed |
| SEC-157-01 | P1 | Notification dedupe is not database-atomic under concurrent creation | `backend/services.py`, `Notification-Idempotency-and-Duplicate-Prevention.md` | Confirmed design limitation; diagnose duplicates before migration |
| SEC-158-01 | P1 | Durable failed-auth/authorization security events and request correlation are incomplete | `backend/main.py`, `backend/platform_governance.py`, `tests/test_platform_governance.py`, `Security-Event-Logging-Assessment.md` | 401/403 API persistence and correlation locally verified; rate-event coverage, trusted-proxy identity, and production alert routing remain open |
| SEC-158-02 | P1 | Audit storage is application-protected but not immutable or tamper-evident | `backend/models.py`, `Audit-Integrity-and-Tamper-Resistance-Assessment.md` | Environment/design gap; no compliance claim |
| SEC-159-01 | P1 | No distributed/general API rate limiter or trusted proxy policy is verified | `backend/security.py`, `backend/main.py`, `Rate-Limiting-Architecture-and-Configuration.md` | Production abuse-control gap; ingress/shared limiter required before scale |
| SEC-160-01 | P1 | Account/file deletion commits DB state before filesystem cleanup, with no retryable reconciliation | `backend/api/operations.py`, `Privacy-Lifecycle-Failure-Recovery.md` | Confirmed lifecycle integrity gap; policy-safe remediation required |
| SEC-160-02 | P1 | Retention, anonymization, consent history, and export-artifact policies are undefined | `Privacy-Data-Inventory.md`, `Data-Retention-and-Anonymization-Assessment.md` | Policy decision required; no irreversible automation added |
| SEC-169-01 | P1 | Cross-entity and database/file reconciliation is not yet verified against an isolated populated target; deletion cleanup remains non-atomic | `scripts/reconcile-read-only.py`, `Prompt-169-Read-Only-Reconciliation-Design.md`, `Prompt-169-File-and-Artifact-Reconciliation.md` | Run approved read-only evidence; implement policy-safe retry/quarantine workflow |

These are evidence gaps or limitations rather than newly confirmed exploits. No severity P0 exploit was confirmed. The next security action is the remaining direct API authorization matrix, followed by isolated concurrency and recovery evidence.
