# Company/HR Portal technical specification

## Ownership invariant

The organization owns the job, hiring decision, offer, onboarding case, and employee relationship. An agency may source and hand over a candidate only through an active company authorization and a candidate consent record. The first valid source of introduction is immutable for fee and audit purposes.

## Core entities

### Job

Existing job ownership remains organization-scoped through `Job.organization_id`. The new `hiring_mode` controls the allowed source boundary:

| Mode | Public direct application | Agency share | Intended use |
|---|---:|---:|---|
| `DIRECT_ONLY` | yes | no | Company-owned direct hiring |
| `AGENCY_ONLY` | no | yes | Controlled agency sourcing |
| `DIRECT_AND_AGENCY` | yes | yes | Mixed sourcing |
| `INTERNAL_REFERRAL` | no | no | Private referral workflow |
| `CONFIDENTIAL` | no | no | Invited/private hiring |

### AgencyJobShare

`AgencyJobShare` is unique per `(job_id, agency_id)` and contains:

- organization, job, agency, and contract foreign keys;
- `PENDING`, `ACTIVE`, `REVOKED`, and `EXPIRED` status;
- permission flags for salary, hiring-manager visibility, candidate contact, interview scheduling, and company feedback;
- maximum submissions and deadline;
- accepting user, accepted timestamp, and revocation timestamp.

Only the owning organization can create or revoke a share. Only an active agency member can accept it. Access must check the share and contract on every read, not only at assignment time.

### Application and consent

The existing application fields are authoritative for the handover projection:

- `source_type`: `DIRECT` or `AGENCY`;
- `submitted_by`: `candidate` or `agency`;
- `current_owner`: `candidate` or `company`;
- `candidate_consent`: `not_required`, `GRANTED`, or `REVOKED`.

`CandidateShareConsent` is append/evidence-oriented per candidate, application, target type, and target ID. A submission is valid only when the matching agency consent is `GRANTED`.

### Offer approval and payroll evidence

Company-owned offers use four ordered approval stages: `RECRUITER`, `HIRING_MANAGER`, `FINANCE`, and `HR`. Each stage is organization-scoped and records the requester, approver, decision note, and timestamp. The candidate receives the offer only after all four stages are approved.

Payroll runs use `DRAFT → CALCULATED → APPROVED → PAID` with `REJECTED` and authorized `REOPENED` branches. Calculation stores an input snapshot and hash in the run totals; every transition appends actor, timestamp, and reason to the state history. Reopening an approved run requires an HR/company administrator and a reason.

## API contract

### Company

- `POST /api/company/jobs/{job_id}/agency-shares`
- `GET /api/company/jobs/{job_id}/agency-shares`
- `POST /api/company/agency-shares/{share_id}/revoke`

All three require a company user, organization ownership of the job/share, an allowed hiring mode, an approved agency, and an active non-expired client contract where applicable.

### Agency

- `GET /api/agency/job-shares`
- `POST /api/agency/job-shares/{share_id}/accept`
- `POST /api/agency/jobs/{job_id}/candidate-submissions`

Candidate submission requires an active accepted share, valid contract, candidate-owned role, granted consent, a non-conflicting application, and available share capacity.

### Candidate

- `POST /api/jobs/{job_id}/agency-consent`
- `DELETE /api/jobs/{job_id}/agency-consent/{agency_id}`

Consent is specific to one job and agency. Revocation withdraws a pre-handover application; after later lifecycle advancement, the normal application withdrawal/decision policy applies.

## Security and privacy rules

- Organization and agency IDs are always derived or verified server-side.
- An agency cannot infer another agency’s share, contract, candidate consent, or application.
- A revoked or expired share immediately removes agency access.
- Candidate consent is required before agency handover; agency assertion alone is insufficient.
- Public job projections exclude internal, confidential, and agency-only jobs.
- Internal salary, statutory, payroll, banking, vendor, and employee data never enters public job or candidate projections.
- Payroll approval, reopen, and paid transitions are organization-scoped and cannot be decided by the requester.
- Every share, consent, handover, revocation, and rejection is audit logged.

## State transitions

```text
Company job: DRAFT → PENDING_REVIEW → APPROVED → PUBLISHED/ACTIVE
Agency share: PENDING → ACTIVE → REVOKED/EXPIRED
Application: SHORTLISTED → SUBMITTED → company pipeline stages → OFFER → HIRED
Consent: GRANTED → REVOKED
```

The transition service must reject terminal-state resurrection and must preserve the original source/consent evidence.

## Acceptance tests

- A direct-only job cannot be shared with an agency.
- A company cannot share a job with an unapproved or contractless agency.
- An agency cannot submit before accepting the share.
- An agency cannot submit without candidate consent.
- A candidate’s direct submitted application cannot be relabeled as an agency introduction.
- Duplicate agency submissions return `409`.
- Submission limits and deadlines are enforced server-side.
- Company application views expose agency source and ownership without cross-tenant data.
- Revoking a share or expiring its contract removes agency access.
- Migrations upgrade, downgrade, and re-upgrade cleanly on the supported databases.
