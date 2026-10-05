# Prompt 169 — Authoritative Data Model

The database is authoritative for business identity, ownership, workflow state, and audit records. Files are artifacts referenced by database metadata; a file existing on disk does not make it authoritative.

| Domain | Authoritative records | Key relationships | Derived or external state |
|---|---|---|---|
| Identity | `User`, `Profile`, `Agency`, `AgencyMember`, `Role` | User membership and agency ownership | Sessions, provider tokens, runtime configuration |
| Jobs | `Company`, `Job`, `JobSource`, `Source` | Job belongs to an agency; sources and company are referenced | Search indexes and provider responses |
| Candidate artifacts | `Resume`, `ResumeVersion`, `ResumeParseAttempt` | Resume belongs to a user; versions and parse attempts reference the resume | Encrypted upload objects and parser output |
| Recruitment | `Application`, `ApplicationEvent`, `ApplicationDecision`, `Offer` | Application links one user and job; events/decisions/offers reference it | Notifications and email delivery |
| Interviews | `RecruitmentStage`, `InterviewRound`, `InterviewSession`, `InterviewEvent`, `InterviewReport`, `InterviewReview` | Interview records follow an application and round | Calendar/provider state |
| Delivery | `Notification`, `NotificationDelivery`, `EmailMessage`, `EmailEvent` | Delivery/event rows reference the notification or message | SMTP/provider delivery state |
| Operations | `Task`, `Run` | Task execution and retry metadata | Worker leases and broker availability |
| Governance | `Audit` | Actor and request metadata where available | Centralized immutable archive is not verified |

Foreign keys and model-level unique constraints are the first integrity authority. Application-level ownership helpers provide the tenant boundary. Polymorphic target strings in some task records and filesystem objects are weaker references and require diagnostic treatment.

Known missing authorities include a versioned consent ledger, retention policy ledger, deletion outbox, quarantine ledger, and a durable storage reconciliation state. Those gaps must not be filled by guessing from age or absence.
