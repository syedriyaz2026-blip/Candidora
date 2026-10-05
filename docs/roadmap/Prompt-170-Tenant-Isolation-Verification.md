# Prompt 170 Tenant Isolation Verification

Agency queries derive context from server-side active membership and agency/job relationships. Candidate and agency application, job, interview, resume, notification, and admin routes use ownership or membership checks. Direct cross-user/cross-agency synthetic API tests in the existing suites reject representative unauthorized access without exposing protected records.

Full agency-member list, report/export, audit-search, background-task, cache, and revocation-race matrix remains unverified. No unauthorized side effect was reproduced.
