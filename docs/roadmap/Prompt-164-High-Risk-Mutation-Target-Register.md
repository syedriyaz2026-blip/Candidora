# Prompt 164 High-Risk Mutation Target Register

| Target | Risk | Existing detector | Remaining evidence |
|---|---|---|---|
| `security.owned/current_user` | P1 authorization bypass | Cross-user/session tests | Full resource matrix |
| `services.quota` | P1 abuse/resource exhaustion | Quota tests | Multi-instance behavior |
| `jobs.create_application` | P1 duplicate business record | Unique/duplicate tests | MySQL race |
| `jobs.complete_interview` | P1 duplicate side effect | Idempotency tests | Concurrent requests |
| `emailer.deliver` | P1 duplicate/false delivery | SMTP ambiguity tests | Live provider ambiguity |
| `resources.upload_resume` | P1 file/parser abuse | Size/malformed/ownership tests | Timeout/concurrency corpus |
| `operations.export_account` | P1 data leakage | Auth/secret omission tests | Full model/resource matrix |
| `operations.delete_account` | P1 irreversible partial failure | Source/test review | Isolated filesystem failure |
| `resume_parser.parse_resume` | P1 resource exhaustion | Format/bound tests | Mutation runner and timeout |
