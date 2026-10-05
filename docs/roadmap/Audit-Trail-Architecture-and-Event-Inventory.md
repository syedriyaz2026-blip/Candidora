# Audit Trail Architecture and Event Inventory

The application stores audit rows in the `audit_logs` database table through `backend.security.audit()`. Rows contain an owned user identifier, action, target identifier, timestamp, and bounded JSON detail. There is no external audit sink, outbox, hash chain, signature, or immutable storage mechanism.

| Event | Trigger | Actor/target | Existing coverage |
|---|---|---|---|
| Register/login/logout | Auth endpoints | Authenticated user/session | IMPLEMENTED locally |
| Profile/resume/role/source changes | Candidate resource endpoints | Owner and target row | IMPLEMENTED locally |
| Application/job/interview decisions | Candidate/agency workflows | Authenticated actor and target | PARTIALLY IMPLEMENTED |
| Membership/admin moderation/role changes | Agency/admin endpoints | Admin or agency actor | IMPLEMENTED locally |
| Account export/deletion | Account endpoints | Account owner | PARTIALLY IMPLEMENTED |
| Failed login/authorization denial | Authentication/dependency failure | Anonymous or attempted actor | MISSING as durable audit events |
| Background task execution | Worker | Task owner/worker | PARTIALLY IMPLEMENTED through task logs, not audit rows |
