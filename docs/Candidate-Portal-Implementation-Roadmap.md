# Candidate Portal implementation roadmap

Updated: 2026-11-09

## Outcome of this implementation slice

The candidate portal now has a durable lifecycle bridge that keeps one People account from job search through employment.

- `User.candidate_status` and `User.employee_status` preserve candidate history while employee access is added.
- `CandidateLifecycleEvent` records status changes with actor, application, offer, and timestamp evidence.
- `OnboardingCase` links one accepted offer to the candidate, company, application, and eventual employee record.
- `CandidateShareConsent` records the company or agency, job, recruiter, resume version, scope, grant, and revocation state.
- Employee records created from offers retain `source_application_id` and `source_offer_id`.
- Candidate APIs expose lifecycle, profile completeness, applications with timeline and withdrawal, privacy settings, data-sharing history, onboarding data, resume quality signals, and secure onboarding document submission.
- Candidate UI adds Lifecycle, typed Onboarding, Privacy & sharing, resume readiness, document versioning, and messaging controls without creating a second login.
- HR APIs and UI provide an organization-scoped onboarding review queue with item-level decisions and activation gating.

The main safety properties are explicit: candidate consent is revocable, organization ownership is checked before a share is granted, onboarding is still HR-reviewed, and employee conversion keeps the original user/application/offer relationships.

## Target lifecycle

```text
REGISTERED
  -> PROFILE_INCOMPLETE -> PROFILE_READY -> APPLICANT
  -> SHORTLISTED -> INTERVIEWING -> OFFERED -> OFFER_ACCEPTED
  -> ONBOARDING -> EMPLOYEE
```

`REJECTED` and `WITHDRAWN` remain terminal user-visible outcomes with a permitted re-entry path through a new application. Existing legacy recruitment states are preserved in application history and mapped into the candidate timeline.

## Delivery plan

### Phase 0 — foundation and migration (completed)

1. Apply migration `as12345678901_candidate_lifecycle`.
2. Deploy the additive model fields and tables.
3. Backfill existing candidate accounts as `REGISTERED`; do not rewrite historical applications.
4. Verify that `as12345678901` is in the current migration chain before the repository head (currently `ay12345678901` in this workspace) and that upgrade succeeds in an isolated SQLite database.

### Phase 1 — identity and lifecycle (completed)

1. Update profile saves to calculate completeness and record `PROFILE_INCOMPLETE` or `PROFILE_READY`.
2. Record `APPLICANT` when a candidate starts an application.
3. Record `OFFERED` when the company or agency issues an offer.
4. Record `OFFER_ACCEPTED` and create the onboarding case on acceptance.
5. Record `ONBOARDING` when HR starts the case and `EMPLOYEE` when HR completes onboarding.

### Phase 2 — consent and visibility (completed backend slice)

1. Require the application/job relationship to match the company or agency target before granting consent.
2. Store the exact target, recruiter, job, application, resume, scope, and timestamps.
3. Expose candidate-owned sharing history and revocation.
4. Keep the candidate as the source of truth for consent; agency/company workflows should consume this record before submission.

### Phase 3 — onboarding hardening (completed)

1. Typed candidate details cover legal identity, address, emergency contact, bank, tax, nominee, and declarations.
2. Document uploads enforce bounded file types and size, maintain encrypted storage, versions, review notes, and resubmission state. OCR is represented by an explicit metadata hook (`NOT_CONFIGURED`) until an organization supplies an OCR provider.
3. Organization-scoped HR review endpoints support `UNDER_REVIEW`, `ACCEPTED`, `REJECTED`, and `RESUBMISSION_REQUIRED` item transitions.
4. Expiring download links and download audit events are implemented for onboarding documents.
5. Employee activation is blocked until the linked candidate onboarding case is explicitly approved for every required item.

### Phase 4 — candidate experience (completed)

1. The profile editor is typed and reports completion guidance with privacy defaults.
2. Resume editing, version comparison, duplicate-version detection, quality scoring, and parser-confidence labels are available through the workspace and candidate portal.
3. Application APIs expose canonical statuses while retaining raw legacy statuses, response due dates, timeline, and candidate withdrawal.
4. The interview center supports timezone-aware scheduling, rescheduling, calendar export/sync, consent, readiness, reminders, preparation material, and candidate-visible feedback.
5. Candidate dashboard cards expose profile/resume readiness, next actions, response SLA, timeline, interviews, offers, and active consents.

### Phase 5 — agency/company collaboration (completed)

1. Agency consent-request records are separate from granted consent.
2. Submission is blocked unless current consent exists for the exact company/job/agency/resume scope.
3. Candidate-facing recipient identity and application ownership transitions are recorded.
4. Recruiter report/block/mute controls and relationship-aware messaging rules are enforced.
5. Company/agency views are organization-scoped and consume consented candidate records.

### Phase 6 — quality, security, and operations (repo implementation completed)

1. End-to-end conversion coverage now runs through candidate submission, HR item approval, and employee activation.
2. Tenant isolation and expiring-link coverage is exercised in the existing boundary/security suites and the new hardening suite.
3. Offer-to-onboarding creation remains idempotent and employee conversion retains source application/offer evidence.
4. Existing retention/legal-hold and encrypted storage controls cover candidate and onboarding records.
5. The production frontend build includes the candidate navigation, upload, status, and timezone paths. Hosted browser/accessibility execution remains a deployment gate.

## API surface added

```text
GET  /api/candidate/lifecycle
GET  /api/candidate/profile/completeness
GET  /api/candidate/privacy
PUT  /api/candidate/privacy
GET  /api/candidate/applications
GET  /api/candidate/sharing
POST /api/candidate/sharing
POST /api/candidate/sharing/{consent_id}/revoke
GET  /api/candidate/onboarding
GET  /api/candidate/onboarding/{case_id}
PUT  /api/candidate/onboarding/{case_id}
POST /api/candidate/onboarding/{case_id}/submit
POST /api/candidate/onboarding/{case_id}/documents
PUT  /api/candidate/onboarding/{case_id}/details
POST /api/candidate/onboarding/{case_id}/documents/{document_id}/download-link
GET  /api/candidate/onboarding/documents/download/{token}
POST /api/candidate/applications/{application_id}/withdraw
GET  /api/candidate/resumes/quality
GET  /api/people/candidate-onboarding
GET  /api/people/candidate-onboarding/{case_id}
POST /api/people/candidate-onboarding/{case_id}/items/{item_key}/review
GET  /api/messages/controls
PUT  /api/messages/controls/{other_user_id}
```

## Release gates

Do not call the Candidate Portal complete until all of the following are true:

- No accepted offer can create a second user account.
- No employee record can be created without an accepted offer or an explicitly audited HR exception.
- No agency/company submission can proceed without exact, current candidate consent.
- A candidate can see and revoke every active share.
- Candidate and employee records remain organization-isolated.
- Onboarding documents have encrypted storage, expiring access, review history, and audit coverage.
- Repository-level backend, migration, and frontend release checks pass. A full hosted browser flow from registration through employee activation is still an environment/deployment gate because it requires the deployed browser target and configured external providers.
