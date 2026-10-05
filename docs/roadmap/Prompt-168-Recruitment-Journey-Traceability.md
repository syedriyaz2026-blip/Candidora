# Prompt 168 Recruitment Journey Traceability

| Journey | Entry points | Persisted outcome | Verification |
|---|---|---|---|
| Candidate | Auth/profile/resume/jobs/applications/interviews | User/Profile/Resume/Job/Application/Interview | Synthetic API suite passed |
| Agency/recruiter | Agency job, application, stage, offer, interview routes | Agency/Member/Job/Application/Offer/Review | Marketplace/workflow tests passed |
| Admin | Admin agency/job/user/workflow endpoints | Moderation/role/workflow/Audit | Admin boundary tests passed |
| Communication | `notify`, email/task worker | Notification/Delivery/Email/Task | Fake/provider fixture tests passed |
| Privacy | Export/delete/settings | Owner records/files/Audit | Export/delete tests passed; policy gaps |

Browser E2E, live delivery, MySQL concurrency, broker runtime, and production operations remain unverified.
