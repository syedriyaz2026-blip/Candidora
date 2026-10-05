# Prompt 100–160 Defect Register

| ID | Severity | Root cause/evidence | Status |
|---|---|---|---|
| Q-155-01 | P2 | Resume/account file unlink occurs after DB commit; no reconciliation | Open; documented |
| Q-157-01 | P1 | Notification dedupe lookup lacks database-atomic uniqueness | Open; duplicate diagnostic and policy decision required |
| Q-158-01 | P1 | Failed auth/denial events and correlation IDs are not consistently durable | Open; event policy required |
| Q-158-02 | P1 | Audit table has no tamper-evident or immutable storage mechanism | Open; operational design required |
| Q-159-01 | P1 | No general distributed limiter or trusted proxy deployment policy | Open; ingress/shared limiter required |
| Q-160-01 | P1 | Retention, anonymization, consent history, and deletion policy are undefined | Open; owner/legal decision required |

No confirmed P0 exploit or cross-tenant data exposure was reproduced. No code fix was justified without policy or deployment prerequisites.
