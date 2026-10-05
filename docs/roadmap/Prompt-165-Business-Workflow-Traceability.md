# Prompt 165 Business Workflow Traceability

| Workflow | Entry/API | Main records | Permission | Outcome/evidence |
|---|---|---|---|---|
| Candidate applies | profile/resume/jobs/applications | User, Profile, Resume, Job, Application, Event | Candidate owner | Synthetic API tests pass; browser/MySQL gaps |
| Agency publishes/reviews | agency job/application/interview routes | Agency, Member, Job, Application, Stage, Offer | Verified active membership/admin | Marketplace tests pass; full revocation matrix open |
| Interview | application interview routes | Round, Session, Event, Report, Review | Candidate/application agency scope | State/idempotency tests pass; concurrent scheduling open |
| Notifications/email | `notify`, worker, emailer | Notification, Delivery, Email, Task | Server-derived recipient/consent | Mocked delivery pass; live provider unavailable |
| Account lifecycle | settings/export/delete | User-owned rows, files, Audit | Current authenticated owner | Export/deletion locally covered; retention policy open |
