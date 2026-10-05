# Known Issues and Roadmap

| ID | Issue | Severity/status | Next verification |
|---|---|---|---|
| SEC-001 | Full direct API role/tenant matrix remains incomplete | P0; partial | Complete tests across candidate, agency, and admin resources |
| DATA-001 | Concurrent lifecycle/idempotency evidence incomplete | P0; open | Run isolated MySQL concurrency tests |
| OPS-01 | No production monitoring, alert routing, or centralized logs | P1; blocked by infrastructure | Configure and observe staging |
| OPS-02 | Redis/Celery runtime and broker recovery unverified | High; blocked by isolated services | Run Compose failure drills |
| DATA-01 | Backup/restore and retention lifecycle unverified | Critical; blocked by approved storage | Perform isolated restore drill |
| SEC-01 | MFA/SSO, malware scanning, OCR, key rotation unavailable | High; partial | Define requirements and implement only with tests |
| TEST-01 | Strict Ruff format gate reports 16 files | P1; open | Format files and rerun CI |
| TEST-02 | Browser E2E/hosted CI not run here | High; unverified | Run seeded workflow in CI |
| PROD-01 | No authorized production target or deployment evidence | P1; blocked | Obtain owner, target, approval, rollback plan |
| HIST-01 | Prompts 01–124 lack authoritative acceptance definitions | Clarification needed | Obtain requirements before claiming completion |

Statuses follow the roadmap evidence classifications. No ambiguous historical requirement has been silently implemented.
