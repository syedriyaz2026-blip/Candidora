# Prompt 163 Mutation Target Register

| Target | Representative mutation | Expected detector | Risk | Practical result |
|---|---|---|---|---|
| `backend/security.py:owned` | Remove user filter | Cross-user API tests | P1 | Safe manual target; covered by existing tests |
| `backend/security.py:current_user` | Skip session/revocation check | Auth/session tests | P1 | Safe manual target; covered by existing tests |
| `backend/services.py:quota` | Remove conditional increment | Quota tests | P1 | Safe manual target; covered locally |
| `backend/api/jobs.py:create_application` | Remove duplicate lookup/constraint | Duplicate application tests | P1 | DB-specific race remains unverified |
| `backend/api/jobs.py:complete_interview` | Remove completion guard | Interview idempotency tests | P1 | Covered locally |
| `backend/emailer.py:deliver` | Treat ambiguous send as SENT/retry | Email failure tests | P1 | Covered locally |
| `backend/api/resources.py:upload_resume` | Weaken byte limit/ownership | Upload tests | P1 | Covered locally |
| `backend/api/operations.py:export_account` | Accept arbitrary user ID | Export isolation tests | P1 | Current route has no user ID |
| `backend/api/operations.py:delete_account` | Skip confirmation/file cleanup | Deletion tests/source audit | P1 | Destructive mutation not run |
| `backend/resume_parser.py` | Remove PDF/DOCX bounds | Parser tests | P1 | Boundary tests partial; framework unavailable |
