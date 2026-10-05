# Privacy Data Inventory

| Data category | Storage | Purpose/access | Retention/deletion/export | Risk |
|---|---|---|---|---|
| Account/profile/contact data | MySQL JSON/columns | Authenticated owner; authorized agency workflow | Cascades on account delete; included in owner export | Policy duration absent |
| Resumes and parsed fields | Encrypted `.runtime/uploads` plus DB JSON/version rows | Candidate owner; workflow references | Resume delete removes row/file; owner export includes rows | Orphan risk after unlink failure |
| Jobs/applications/interviews | MySQL relational rows | Candidate/agency/admin authorization | Foreign-key cascades/ownership rules; owner export where `user_id` exists | Retention policy absent |
| Sessions/auth attempts | MySQL | Authentication/security | No automated expiry cleanup observed; sessions are checked at access | Growth/retention gap |
| Notifications/email/audit | MySQL | User communication/investigation | Normal DB lifecycle; no approved retention period | Historical privacy policy needed |
| Provider credentials | Encrypted DB/environment config | Owner/provider operations | Excluded from public export; no plaintext export | Key/backup lifecycle unverified |
| Logs/task payloads | Local application logs/DB JSON | Operations and worker state | No centralized retention policy | Minimize and monitor |
