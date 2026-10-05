# Consolidated Product Backlog

| ID | Priority | Area / current gap | Evidence | Acceptance criteria | Effort | Dependencies | Status |
|---|---|---|---|---|---|---|---|
| SEC-001 | P0 | Complete direct API role/tenant matrix | `backend/security.py`, `backend/api/agency.py`, `tests/test_marketplace.py`, `tests/test_api.py`, Release Readiness | Candidate, agency roles, admin, manipulated IDs, removal all pass isolated tests | 3–5 days | Synthetic role fixtures | Partially implemented — deterministic current-agency context fixed and tested; full matrix remains open |
| DATA-001 | P0 | Prove concurrent lifecycle/idempotency safety | `backend/api/jobs.py`, `backend/models.py`, Release Readiness | Concurrent submit/decision/interview tests preserve one valid state/event | 5–10 days | Isolated MySQL | Partially implemented |
| OPS-001 | P0 | Backup/restore and key/file recovery | `Backup-and-Recovery-Readiness.md` | Isolated restore of DB, encrypted files, key/config metadata succeeds | 3–7 days | Approved isolated storage | Blocked by dependency |
| SEC-002 | P1 | Bounded adversarial upload/parser tests | `backend/api/resources.py`, Remaining Matrix 131 | Oversize, malformed, parser failure, cleanup, authorization tests pass | 2–4 days | Synthetic files | Implemented but not fully verified |
| OPS-002 | P1 | Verify Redis/Celery worker and scheduler recovery | `workers/`, `scheduler/`, docker compose | Broker restart, lease recovery, retry/dead-letter, heartbeat tests pass | 4–8 days | Docker/Redis | Blocked by dependency |
| TEST-001 | P1 | Run hosted CI and close format gate | `.github/workflows/ci.yml`, CI-CD report | Hosted workflow green; 16 format findings resolved without suppressions | 1–3 days | CI runner | Open |
| E2E-001 | P1 | Candidate/agency/admin browser workflows | `frontend/e2e/`, Testing Baseline | Seeded workflows pass with no real providers | 3–6 days | Running services/browser | Unverified |
| OPS-003 | P1 | Monitoring, alert routing, incident ownership | Operational Monitoring/Alerting reports | Sanitized logs, metrics, alerts, owners and staging observation verified | 5–10 days | Approved monitoring service | Blocked by dependency |
| PROD-001 | P1 | Authorized deployment and rollback | Deployment reports | Target, backup, migration gate, smoke, rollback, observation window approved | 3–7 days | Release owner/target | Blocked by dependency |
| UX-001 | P2 | Authenticated accessibility/responsive pass | UI audits | Keyboard, focus, labels, contrast, error/empty states pass representative viewports | 2–5 days | Browser E2E | Partial |
| MAIL-001 | P1 | Controlled provider delivery and ambiguity handling | `backend/emailer.py`, Release Readiness | Fixture and approved non-production delivery prove no false success/duplicate send | 3–6 days | Test provider | Unverified |
| SEC-003 | P1 | Recovery/MFA/key-rotation requirements | Production Security report | Product decision and tested design exist before implementation | 5–15 days | Product/security decision | Requirement unclear |
| PERF-001 | P2 | Establish latency/throughput baseline | Performance report | Reproducible API/import/matching/worker benchmarks with agreed targets | 3–6 days | Isolated load environment | Not measured |
| PROD-002 | P2 | Retention and malware/OCR policy | Privacy docs | Approved retention/scanner decision and tests/documentation | 3–8 days | Security/product owner | Partial |
| FEAT-001 | P4 | Semantic matching provider | Matching source and roadmap | Privacy, cost, acceptance criteria, and opt-in design approved | 10–20 days | Product decision/provider | Defer |

P0: 3 items. P1: 8 items. P2: 3 items. P3: 0 items. P4: 1 item. Estimates are engineering ranges and exclude external approval or calendar waiting time.

Prompt 148 security review: no confirmed exploitable vulnerability was reproduced in the focused sequential auth/authorization/OAuth/upload suite. SEC-001 remains partially verified; production secret management, malware scanning, MFA/recovery, monitoring, backup, and full role/resource coverage remain open.
