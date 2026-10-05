# Next-Version Release Gates

| Gate | Evidence required | Responsible role | Status |
|---|---|---|---|
| Authorization/tenant isolation | Direct API matrix and regression pass | Security/application owner | Partial |
| Data integrity | Isolated MySQL concurrency, idempotency, migration pass | Backend/DB owner | Open |
| Candidate/agency workflow | Seeded E2E and truthful state/notification checks | QA/product owner | Open |
| Upload/privacy | Adversarial parser/file tests and log review | Security/backend owner | Partial |
| CI quality | Hosted workflow green; format findings closed | Engineering owner | Unverified |
| Worker/integration | Redis/Celery recovery and controlled provider fixtures | Operations/backend owner | Blocked |
| Performance | Approved benchmark baseline and targets | Engineering/operations | Not measured |
| Monitoring/incident | Sanitized centralized telemetry, alerts, owners, staging window | Operations/security owner | Blocked |
| Backup/recovery | Isolated restore of DB/files/keys/config | DB/operations owner | Blocked |
| Deployment/rollback | Authorized target, migration gate, smoke, rollback, approval | Release owner | Blocked |
| Documentation | Handbook, runbooks, known issues current | Project owner | Verified with gaps |

No gate is waived because a configuration file exists. Production release remains blocked until critical gates have evidence and an authorized owner accepts residual risk.
