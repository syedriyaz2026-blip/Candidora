# Security and Data Integrity Roadmap

## Confirmed controls

Argon2 passwords, session cookies, CSRF/origin checks, request size limits, ownership dependencies, agency membership checks, admin guards, encrypted resume storage, validation redaction, audit records, and deterministic multi-agency selection are implemented and locally tested (`backend/security.py`, `backend/main.py`, `tests/test_api.py`, `tests/test_marketplace.py`).

## Prioritized findings

| ID | Finding / certainty | Safest response | Proof / release |
|---|---|---|---|
| SEC-001 | Full role/object matrix is incomplete; **partially confirmed gap** | Add direct API tests across roles/resources; do not change permissions speculatively | Must pass before release; P0 |
| DATA-001 | Concurrent lifecycle behavior is not fully evidenced; **confirmed evidence gap** | Isolated MySQL conditional-transition/idempotency tests | Must pass before release; P0 |
| DATA-002 | Backup restore not evidenced; **confirmed operational gap** | Isolated restore drill with encrypted files and keys | Blocks release; P0 |
| FILE-001 | Malware/OCR/sandbox scanning unavailable; **confirmed limitation** | Keep uploads bounded/encrypted/authorized; decide scanner requirement | Blocks only if required by product; P1 |
| AUTH-001 | MFA/SSO/recovery not present; **confirmed feature gap** | Obtain requirements before implementation; protect current sessions | Product/security decision; P1 |
| INT-001 | Live SMTP/OAuth/provider behavior unverified; **confirmed environment gap** | Fixture failures and approved test recipient only | Blocks claims, not local development |

No unconfirmed vulnerability is presented as a finding. Do not reset or recreate a database after connectivity failure; preserve evidence and follow approved recovery.
