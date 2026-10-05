# Prompt 165 Requirements Traceability Matrix

| ID | Requirement | Scope | Implementation/test evidence | Status | Gap/next action |
|---|---|---|---|---|---|
| REQ-001 | Authenticate and protect mutations | User/session | `backend/security.py`, auth tests | VERIFIED | Production ingress/recovery gaps remain |
| REQ-002 | Enforce owner/tenant access | Candidate/agency/admin | `owned`, membership guards, API tests | IMPLEMENTED_NOT_VERIFIED | Complete object matrix and revocation races |
| REQ-003 | Prevent duplicate applications | Candidate/job | Unique constraint, API tests | VERIFIED locally | MySQL race unverified |
| REQ-004 | Bound uploads/parsing | Candidate documents | resources/parser/tests | VERIFIED locally | Scanner/sandbox/timeout absent |
| REQ-005 | Preserve interview lifecycle | Candidate/agency | jobs/interviews/tests | IMPLEMENTED_NOT_VERIFIED | Full concurrency/browser evidence |
| REQ-006 | Handle notification/email truthfully | Users/contacts | services/emailer/worker/tests | PARTIALLY_IMPLEMENTED | Dedupe race/live provider gaps |
| REQ-007 | Export only subject data | Account owner | operations/public serializer/tests | VERIFIED locally | Export policy/artifact limits |
| REQ-008 | Delete/deactivate safely | Account owner | operations/security/tests | PARTIALLY_IMPLEMENTED | File cleanup reconciliation/policy |
| REQ-009 | Audit administrative actions | Admin/agency | Audit helper/admin tests | IMPLEMENTED_NOT_VERIFIED | Failed security events/tamper resistance |
| REQ-010 | Rate-limit abuse-sensitive operations | Public/owners | AuthAttempt/quota/tests | PARTIALLY_IMPLEMENTED | Distributed limiter/trusted proxy |
| REQ-011 | Produce reproducible quality evidence | Engineering | docs/quality, CI, test commands | IMPLEMENTED_NOT_VERIFIED | Hosted/runtime gates |
| REQ-012 | Original Prompts 100–124 acceptance | Historical | Definitions unavailable | INSUFFICIENT_EVIDENCE | Recover authoritative source |
