# Database

MySQL 8.4 is the deployment database. SQLite is supported only for isolated development/unit testing. Timestamps represent UTC; MySQL DATETIME(6) retains microseconds for queue eligibility and ordering.

Main relations:

- `users` owns sessions, profile, resumes, roles, sources, connections, jobs, contacts, emails, schedules, notifications and audit records.
- `resumes` stores structured extraction; `resume_versions` records original digest/parser version. Files are encrypted outside the web root.
- `job_roles` selects a resume and stores validated preferences; source selection is validated against the same user.
- `companies` has a unique normalized name per user.
- `jobs` has a unique canonical URL fingerprint per user. `job_source_mappings` preserves external IDs/URLs and is unique per source/external ID.
- `job_matches` is unique per job/role. Its explanation records the weights used, matched/missing skills, known criteria and concerns.
- `applications` is unique per user/job, with append-only `application_events`. User-reported submission requires evidence.
- `email_messages` and `email_events` distinguish draft, queued, scheduled, sending, SMTP accepted, failure, and uncertain acceptance.
- `scheduler_jobs`, `scheduler_runs`, `worker_jobs` separate configuration, execution history, and recoverable work.
- `usage_quotas` uses atomic conditional increments and unique user/key/period constraints.

The scale migration adds composite tenant-aware indexes for the highest-volume access patterns: recent jobs, role match scores, application history, due schedules, run history, task status and notification history. Reporting endpoints select aggregate/count projections instead of materializing complete tenant datasets. Continue to review query plans as tenant sizes and MySQL versions change; indexes are not a substitute for retention and archival policies.

Profile, role preferences, extracted documents, and matching explanations use typed/validated JSON where a rigid relational schema would make user configuration cumbersome. Core ownership and identity relations use foreign keys. Current lists of skills are JSON, not a fully normalized skills taxonomy. Account deletion cascades owned rows; resume deletion clears role references. Role deletion removes its application/run history after explicit UI confirmation.

```powershell
.venv\Scripts\alembic.exe upgrade head
.venv\Scripts\alembic.exe check
.venv\Scripts\alembic.exe revision --autogenerate -m description
.venv\Scripts\alembic.exe downgrade -1
```

Review generated migrations. MySQL precision changes need an explicit migration; they are not detected by Alembic's default type comparator. Back up before downgrades. The `jobagent_test` database may be reset by tests; never point `TEST_DATABASE_URL` at application data. MySQL bootstrap creates the development database without accessing another instance.
