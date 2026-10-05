# Prompt 165 Business Invariant Verification

| Invariant | Safeguard/evidence | Status |
|---|---|---|
| Unauthenticated users cannot access protected resources | Session dependency and API tests | VERIFIED locally |
| User/agency ownership cannot be replaced by request IDs | Ownership/membership queries and cross-tenant tests | IMPLEMENTED_NOT_VERIFIED full matrix |
| Duplicate application does not create a second record | DB unique constraint and tests | VERIFIED locally |
| Invalid interview completion does not persist | State guards/idempotency tests | VERIFIED locally |
| Failed email is not reported as delivered | `ACTION_REQUIRED` path/tests | VERIFIED with mocks |
| Deleted account cleanup is recoverable | DB commit before file unlink | PARTIALLY_IMPLEMENTED |
| Retention cleanup cannot run without policy | No cleanup worker | VERIFIED absence of unsafe automation |
