# Candidora Product Expansion — Current State Audit

This audit prevents reimplementing capabilities already present in the repository.

| Requested capability | Current evidence | State |
|---|---|---|
| Candidate onboarding | Dashboard setup checklist added in `frontend/src/pages/Dashboard.tsx` | Implemented locally |
| Application timeline | `ApplicationEvent`, detailed application API, and timeline UI in `Jobs.tsx` | Existing and usable |
| Agency pipeline | Configurable stages, grouped pipeline API, stage movement, decisions, offers | Existing and usable |
| Interview workflow | Candidate and agency sessions, consent/readiness history, completion evidence, agency review, candidate/agency calendar export, provider sync, and scheduler reminders | Partial; live provider authorization remains unverified |
| Matching explanations | Versioned deterministic score with matched/missing/uncertain evidence | Existing and usable |
| Skills-gap guidance | Tenant-scoped role endpoint and per-role coverage display | Implemented |
| Saved searches | Persisted candidate views plus scheduler-backed daily/weekly in-app alerts | Implemented; provider email delivery remains dependent on configured SMTP |
| Saved jobs/watchlist | Tenant-scoped save/remove API, authorized saved-only filter, detail action, and Jobs quick view | Implemented |
| Notification preferences | Settings API, daily summary, match-alert, quiet-hours, worker-backed email delivery, retries, failure records, opt-out/inactive-account suppression, and admin aggregate queue health | Partial; provider credentials, external alert routing, and a database-enforced dedupe constraint remain |
| Account export/deletion | API and settings UI, password-confirmed reversible deactivation, permanent deletion, and product-event retention enforcement | Partial; backup/provider propagation policy remains |
| Agency membership | Agency owner/member lifecycle, expiring token invitations, acceptance, and tenant isolation | Partial; broader org administration and provider email delivery remain |
| Analytics | Candidate/agency dashboards, allowlisted privacy-filtered product events, opt-out enforcement, admin aggregates, time-bounded recruitment funnel, distinct source attribution, and aggregate returning-user reporting | Implemented locally; production analytics governance and deeper cohort reporting remain |
| Consent history | Append-only owner-scoped purpose/version ledger with grant and revoke events, source, and audit records | Implemented locally; legal purpose catalog and downstream policy enforcement remain |
| Two-factor authentication | Authenticator setup, encrypted secret, signed login challenge, recovery codes, verification, disable flow, and Settings UI | Partial; account recovery and email verification are implemented, provider delivery remains |
| Resume malware quarantine | Pre-parse deterministic signature/executable gate plus optional bounded fail-closed antivirus command with QUARANTINED parse attempts | Partial; production scanner deployment and asynchronous provider scan remain |
| Calendar synchronization | Interview scheduling, ICS export, separate Google/Microsoft calendar OAuth connections, and provider event creation APIs | Partial; live provider authorization and event delivery remain unverified |
| Object storage | Encrypted local adapter plus configurable S3-compatible backend, ownership-checked six-minute download links, and backend-aware readiness checks | Partial; production credentials, bucket policy, and deployment verification remain |
| Backup/restore automation | Operational documentation, non-destructive encrypted-storage manifests, and database backup artifacts with checksum verification | Partially implemented; approved backup destination, isolated restore drill, and retention policy remain |

The next implementation work should target the remaining foundations with the highest dependency fan-out: legal purpose-catalog and retention-policy enforcement on top of the consent ledger, production antivirus deployment, isolated backup/restore drills, and operational monitoring. Existing timelines, pipelines, matching, notifications, and interviews should receive regression and operational hardening rather than duplicate screens.
