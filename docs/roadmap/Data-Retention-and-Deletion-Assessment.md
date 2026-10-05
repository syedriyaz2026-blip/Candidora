# Data Retention and Deletion Assessment

| Area | Current behavior | Status |
|---|---|---|
| Resume deletion | Ownership-checked API deletes DB row and referenced encrypted file | Implemented and locally tested |
| Account deletion | Password and confirmation required; deletes user cascade records and owned resume files | Implemented and locally tested; backup implications unverified |
| Export | Authenticated owner export filters sensitive model fields | Implemented and locally tested |
| Sessions | Logout/revocation paths exist; expiry checked on access | Implemented and tested |
| Notifications/email/audit | Records remain according to normal DB lifecycle | Retention policy not established |
| Inactive accounts/withdrawn applications/expired interviews | No approved automated retention policy found | Not implemented / policy needed |
| Temporary files | Upload path uses in-memory read and generated storage keys; broad cleanup policy absent | Partially implemented |
| Backups containing deleted data | No backup system or deletion propagation policy verified | Unknown |

No legal retention period or compliance claim is made. Automated irreversible cleanup should wait for an approved policy, bounded scope, audit logging, dry-run, and recovery decision.
