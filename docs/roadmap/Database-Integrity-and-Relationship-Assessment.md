# Database Integrity and Relationship Assessment

## Verified model inventory

| Entity | Relationships | Integrity controls | Verified concerns | Proposed action |
|---|---|---|---|---|
| User / Profile | Profile belongs to User | Unique email; unique profile; cascades | Profile updates are request-transaction scoped | Keep current controls |
| Agency / AgencyMember | Member links Agency and User | Unique owner; unique agency/user pair; foreign keys | Membership changes need broader concurrent authorization testing | Prompt 156 follow-up |
| Resume / ResumeVersion / ParseAttempt | Versions and attempts belong to Resume/User | Foreign keys, cascades, generated storage key | Filesystem orphan possible after delete unlink failure | Add reconciliation design |
| Job / JobSource / Company | Job belongs to Company; mapping links source/job | User-scoped uniqueness and foreign keys | Concurrent import relies on constraints plus application lookup | Add conflict handling test |
| Application / Events / Decisions / Offer | Application links User/Job/Role; children cascade | Unique user/job application; foreign keys; unique offer | Status writes are not version-checked | Add optimistic/conditional transition design |
| InterviewRound / Session / Report / Review | Session links application/round; report links session | Unique application/round, session key, completion key, report | Scheduling/status writes are last-write-wins | Add conflict test and policy |
| Notification / Delivery | Delivery belongs to notification | Foreign keys; delivery rows | Dedupe lookup has no unique database constraint | Consider unique user/dedupe key after data diagnostic |
| Task / Run / Schedule | Tasks and runs link owned role/job work | Foreign keys and schedule uniqueness | Polling/retry semantics are at-least-once | Preserve idempotent service checks |

No confirmed orphan rows or duplicate rows were queried from active application data.
