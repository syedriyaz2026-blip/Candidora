# Candidate Portal implementation roadmap

Updated: 2026-11-09

## Outcome of this implementation slice

The candidate portal now has a durable lifecycle bridge that keeps one People account from job search through employment.

- `User.candidate_status` and `User.employee_status` preserve candidate history while employee access is added.
- `CandidateLifecycleEvent` records status changes with actor, application, offer, and timestamp evidence.
- `OnboardingCase` links one accepted offer to the candidate, company, application, and eventual employee record.
- `CandidateShareConsent` records the company or agency, job, recruiter, resume version, scope, grant, and revocation state.
- Employee records created from offers retain `source_application_id` and `source_offer_id`.
- Candidate APIs expose lifecycle, profile completeness, applications with timeline, privacy settings, data-sharing history, onboarding data, and onboarding document submission.
- Candidate UI adds Lifecycle, Onboarding, and Privacy & sharing destinations without creating a second login.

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
4. Verify that `as12345678901` is in the current migration chain before the repository head (currently `av12345678901` in this workspace) and that rollback succeeds in an isolated database.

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

### Phase 3 — onboarding hardening (next)

1. Replace the JSON candidate-details editor with typed sections for legal identity, address, emergency contact, bank, tax, nominee, and declarations.
2. Add document upload progress, MIME/type validation, OCR status, version replacement, review comments, and resubmission requests.
3. Add organization-scoped HR review endpoints for `UNDER_REVIEW`, `ACCEPTED`, `REJECTED`, and `RESUBMISSION_REQUIRED` item transitions.
4. Add expiring download links and download audit events for onboarding documents.
5. Prevent employee role activation until HR approval and configured joining-date policy allow it.

### Phase 4 — candidate experience

1. Add a typed profile editor with completion guidance and privacy defaults.
2. Add resume editor/templates, duplicate detection, quality scoring, version comparison, and explicit parser-confidence labels.
3. Normalize application statuses in the API while retaining legacy raw status for compatibility.
4. Add interview center with timezone, rescheduling, reminders, preparation material, and shareable feedback rules.
5. Add candidate dashboard cards for next action, response SLA, timeline, and active consents.

### Phase 5 — agency/company collaboration

1. Add agency consent-request records separate from granted consent.
2. Block submission unless a current consent exists for the exact company/job/agency/resume scope.
3. Add candidate-facing recipient identity and application ownership transitions.
4. Add recruiter report/block/mute controls and relationship-aware messaging rules.
5. Add company/agency views that reveal only consented fields and organization-owned applications.

### Phase 6 — quality, security, and operations

1. Add end-to-end conversion tests: offer acceptance → case creation → candidate submission → HR approval → employee activation.
2. Add adversarial tenant-isolation tests for consent, onboarding documents, employee records, and temporary links.
3. Add race-condition tests for duplicate onboarding cases and duplicate employee creation.
4. Add retention/legal-hold behavior for candidate and onboarding data.
5. Add mobile accessibility coverage for candidate navigation, document upload, status labels, and timezone rendering.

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
```

## Release gates

Do not call the Candidate Portal complete until all of the following are true:

- No accepted offer can create a second user account.
- No employee record can be created without an accepted offer or an explicitly audited HR exception.
- No agency/company submission can proceed without exact, current candidate consent.
- A candidate can see and revoke every active share.
- Candidate and employee records remain organization-isolated.
- Onboarding documents have encrypted storage, expiring access, review history, and audit coverage.
- A full browser flow passes from registration through employee activation.
