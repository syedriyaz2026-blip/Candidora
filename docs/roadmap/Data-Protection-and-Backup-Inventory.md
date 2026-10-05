# Data Protection and Backup Inventory

| Category | Storage | Sensitivity | Backup coverage | Recovery dependencies | Verification |
|---|---|---|---|---|---|
| Users, sessions, auth attempts | SQLAlchemy DB tables | Sensitive | Unknown; no backup service | DB, migrations, JWT config | Synthetic account/login checks |
| Agencies and memberships | DB `agencies`, `agency_members` | Confidential | Unknown | DB, role policy | Membership/tenant checks |
| Profiles and parsed resumes | DB profile/resume JSON | Sensitive personal data | Unknown | DB, encryption key | Ownership and export checks |
| Original resume files | `STORAGE_PATH` encrypted files | Sensitive personal data | Absent/unverified | Files, encryption key, config | SHA-256 and decrypt synthetic file |
| Jobs, matches, applications | DB job/application tables | Confidential | Unknown | DB, migrations | Relationship/count checks |
| Interviews, offers, feedback | DB interview/report/offer tables | Sensitive | Unknown | DB, migrations, permissions | Workflow state checks |
| Notifications/email metadata | DB notification/email tables | Confidential | Unknown | DB, provider config | Delivery state checks |
| Audits, tasks, workflows, heartbeats | DB operational tables | Confidential | Unknown | DB, worker/scheduler config | Aggregate record checks |
| Provider/integration configuration | DB plus environment secrets | Sensitive | Unknown/should be separate | OAuth/SMTP secrets, encryption key | Config inventory, no plaintext export |
| Migration state | `alembic_version` in DB and `database/migrations` | Internal | Source-controlled migrations; DB backup unknown | Exact source revision | Alembic head/drift checks |

The application data path is database plus `STORAGE_PATH`; a database-only backup would not recover resume contents. No real backup artifact was inspected and no restore was attempted.
