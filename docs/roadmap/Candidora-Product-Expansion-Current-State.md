# Candidora Product Expansion — Current State Audit

This audit prevents reimplementing capabilities already present in the repository.

| Requested capability | Current evidence | State |
|---|---|---|
| Candidate onboarding | Dashboard setup checklist added in `frontend/src/pages/Dashboard.tsx` | Implemented locally |
| Application timeline | `ApplicationEvent`, detailed application API, and timeline UI in `Jobs.tsx` | Existing and usable |
| Agency pipeline | Configurable stages, grouped pipeline API, stage movement, decisions, offers | Existing and usable |
| Interview workflow | Candidate sessions, consent/readiness, completion evidence, agency review | Existing and usable |
| Matching explanations | Versioned deterministic score with matched/missing/uncertain evidence | Existing and usable |
| Saved searches | Persisted candidate views plus scheduler-backed daily/weekly in-app alerts | Partial; UI controls for alert frequency and email delivery remain |
| Notification preferences | Settings API and UI controls exist | Partial; provider delivery and preference enforcement require verification |
| Account export/deletion | API and settings UI exist | Partial; backup/provider propagation policy remains |
| Agency membership | Agency owner/member lifecycle and isolation exist | Partial; invitation delivery and broader org administration remain |
| Analytics | Dashboard and admin aggregates exist | Partial; product event model and privacy-safe analytics pipeline missing |
| Two-factor authentication | No complete user-facing flow found | Missing |
| Resume malware quarantine | Parser and upload exist; malware sandbox absent | Missing |
| Calendar synchronization | Interview scheduling exists; provider sync absent | Missing |
| Object storage | Runtime filesystem storage exists | Partial; production object storage and signed URLs missing |
| Backup/restore automation | Operational documentation exists | Unverified |

The next implementation work should target missing foundations with the highest dependency fan-out: explicit consent/retention records, two-factor authentication, object storage abstraction, product event instrumentation, and alert controls/email delivery. Existing timelines, pipelines, matching, notifications, and interviews should receive regression and operational hardening rather than duplicate screens.
