# Prompt 162 Business Invariant Register

| Invariant | Implementation | Verification | Result |
|---|---|---|---|
| Protected resources require authentication/ownership | `current_user`, `owned`, membership helpers | API/marketplace tests | VERIFIED PASS in tested scope |
| Applications remain unique per candidate/job | DB unique constraint and service lookup | API regression tests | VERIFIED PASS locally; MySQL race unverified |
| Interview completion is idempotent | completion key/status guard | API/workflow tests | VERIFIED PASS locally |
| Resume paths use generated keys and ownership | resources API/security helper | upload/download tests | VERIFIED PASS locally |
| Failed/ambiguous email is not falsely marked delivered | email state machine | email tests | VERIFIED PASS with mocks |
| Failed file cleanup is recoverable | DB commit then unlink | source audit | DEFECT FOUND — NOT FIXED |
| Retention does not delete without policy | no cleanup worker | source/docs | VERIFIED absence of destructive automation |
