# Recruitment workflow contract

This document is the product contract for the candidate, company, agency, HR, and administrator journeys. API behavior and UI labels must agree with these rules.

## Ownership and access

- A company owns its job and candidate records.
- An agency may post for a company only through an explicit active agency–company authorization.
- The authorizing company controls whether the agency may create, edit, publish, or view candidate records.
- Agency recruiters see only candidates for jobs in their active agency scope.
- Candidates see their own profile, resume, match explanation, application, interview evidence, and decisions.
- Administrators can moderate verified accounts and job publication, with audit logging.

## Default safety decisions

- Agency and company accounts start as `PENDING` and cannot publish until verified.
- Jobs are created as `DRAFT`; submission moves them to `PENDING_REVIEW`.
- Only an approved reviewer can move a job to `ACTIVE`/`PUBLISHED`.
- The public board shows only active, approved, non-expired jobs.
- Editing requirements after an application creates a new job requirements version and preserves the prior match snapshot.
- A candidate may prepare an application once per job. A submitted, rejected, withdrawn, or hired application cannot be silently duplicated.
- Automated scoring is advisory. HR may override a shortlist or rejection, and every decision stores the score/version/reason available at that time.
- A score below the eligibility threshold is explained to the candidate; it is not a hidden or discriminatory exclusion.
- AI screening requires disclosure and explicit consent. A technical failure produces a retry/manual-review path, never an automatic rejection.
- Interview scheduling uses the selected timezone, supports reschedule/cancel, and records no-show outcomes as human-reviewable events.

## Match policy

The default score is a weighted, explainable estimate:

- mandatory skills: 50%
- preferred skills: 20%
- experience range: 15%
- location/work mode: 10%
- profile completeness/evidence: 5%

No mandatory skills and no usable candidate evidence produce `MANUAL_REVIEW`, not an automatic 100% match. A candidate with no skills or active resume cannot be auto-shortlisted. Thresholds are configurable per job, but the default candidate-facing eligibility threshold is 50% and the auto-shortlist suggestion threshold is 75%.

## Lifecycle

`DRAFT → PENDING_REVIEW → ACTIVE → PAUSED → ACTIVE → CLOSED`

An active job whose expiry time passes becomes `EXPIRED`. Rejection returns to `REJECTED`; reopening creates a new draft review cycle. Every transition records actor, reason, timestamp, and notification targets.

## Notification contract

- candidate: application received, under review, shortlisted, interview invitation, reschedule/cancel, outcome
- HR/agency: new application, manual-review request, interview completion, no-show, technical failure
- company owner: agency submission, moderation decision, candidate-stage changes where authorized
- administrator: verification requests, moderation queue, delivery or processing failures

## Retention and fallback

- Resumes and application evidence follow the account retention setting.
- Interview transcripts/recordings are retained only when explicitly enabled and are access-controlled.
- AI/matching outage falls back to manual review and records the failed service event.
- Legal holds prevent deletion until released.

## Implementation order

1. Normalize ownership/RBAC and job lifecycle.
2. Enforce match policy, application safeguards, and versioned audit snapshots.
3. Complete interview consent, scheduling, reminders, and human review.
4. Complete notifications, retention, analytics, quotas, and end-to-end workflow tests.
