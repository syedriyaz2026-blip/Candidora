# Agency and Recruiter Portal — Formal Requirements

## Purpose and boundary

The Agency Portal is an authorized recruiting workspace between a company and a candidate. It may source, screen, represent, submit, coordinate, and hand over candidates. It does not become an employer and must never inherit company payroll, leave, attendance, HR-document, or employee-record access.

The company remains the owner of a company job, the final hiring decision, the official offer, onboarding, and the employment relationship.

## Actors and permissions

| Actor | Required capabilities |
| --- | --- |
| Agency owner | Agency verification, contracts, billing, members, compliance, all agency records |
| Agency manager | Recruiter assignment, job assignment, submission review, performance, client activity |
| Recruiter | Assigned sourcing, consent requests, screening, submission, interview coordination, candidate communication |
| Sourcer | Candidate discovery and sourcing records; cannot submit or issue offers |
| Finance user | Contracts, fees, invoices, disputes; no candidate documents by default |
| Company user | Company jobs, agency assignments, candidate decisions, official offers, joining, placement confirmation |
| Candidate | Profile, resume, consent decisions, withdrawal/revocation, interview and offer responses |

Access is scoped by agency, company contract, job assignment, recruiter assignment, candidate consent, and—where applicable—candidate submission. A suspended, rejected, expired, or closed agency cannot perform operational actions.

## Agency verification requirements

The agency must maintain legal name, brand name, registration number, tax details, registered and office addresses, website, contacts, owner, license information, specialization, service geography, industries, recruiter/client counts, compliance documents, and payment details.

Lifecycle:

```text
PENDING → DOCUMENTS_PENDING → UNDER_REVIEW → APPROVED/VERIFIED → ACTIVE
                                      ↘ REJECTED
ACTIVE → SUSPENDED/CLOSED
```

Operational access requires `APPROVED`, `VERIFIED`, or `ACTIVE`. Submission of verification data is auditable and requires the required identity fields and at least one compliance document.

## Commercial relationship requirements

Contracts must capture agency, company, contract number, dates, status, contract type, exclusivity, scope, fee type, percentage/fixed fee, replacement period, payment terms, candidate ownership period, submission limits, confidentiality/data-processing terms, contacts, and approval history.

Commercial changes must be versioned. An active version is immutable; a revision creates a draft snapshot, records the actor and change note, and becomes effective only after the authorized approval. Placement fees create invoice records with currency, tax, provider references, and append-only payment/credit/refund/void events. Finance projections must not include candidate documents. Replacement-period reconciliation must be idempotent and preserve dispute/credit/refund history.

Company-job visibility requires all of:

```text
Agency is approved/verified/active
AND contract is active and not expired
AND company explicitly assigned the agency to the job
AND the agency accepted the assignment
```

## Candidate sourcing and consent

The agency must maintain a sourcing record distinct from an application. Sourcing states are `PROSPECT`, `CONTACTED`, `INTERESTED`, `CONSENT_PENDING`, `CONSENT_GRANTED`, `PROFILE_INCOMPLETE`, `SCREENING`, `SUBMISSION_READY`, `SUBMITTED`, `WITHDRAWN`, `NOT_INTERESTED`, and `DUPLICATE`.

Consent is explicit, job-specific, agency-specific, and auditable. It must record candidate, agency, recruiter, company, job, resume, information scope, consent types, method, version, grant time, expiry, and revocation. The supported consent types are contacting, storing, representing, profile sharing, resume sharing, contact-detail sharing, interview scheduling, document sending, post-rejection retention, and post-placement retention.

Candidates receive a candidate-facing request that identifies the agency, recruiter, company, job, resume, and information scope. They can approve, reject, or later revoke future sharing.

## Submission and duplicate rules

An `AgencyCandidateSubmission` is required for every company-facing agency submission. It links candidate, agency, recruiter, company, job, role, resume, consent, summary, availability, salary expectation, notice period, visibility rules, fee terms, status, duplicate outcome, and handover state.

The system must reject submission when the agency, contract, assignment, consent, resume, or required data is invalid; the resume is archived/deleted; a submission limit is exceeded; or a candidate is already submitted for the same job. It must preserve first-submission provenance and distinguish direct applications, prior company records, other-agency submissions, duplicates, and ownership disputes.

## Pipeline, interviews, and offers

Internal agency stages and company-visible stages are separate. Internal recruiter notes never become company-visible by default; company-private feedback never becomes agency-visible by default.

The agency may propose and coordinate interviews, send reminders, track attendance, and record recruiter feedback. The company owns final interview decisions and official offers. For company-owned jobs, the agency offer endpoint is forbidden; the company offer endpoint is authoritative.

Recruiters require an approved assignment before requesting consent or submitting a candidate. Assignments may be scoped to a client, job, candidate, or combination of those scopes and may be revoked. Internal messages must be bound to a permitted business context, validate attachment metadata and size, and carry retention metadata. Expired messages are redacted unless a legal hold applies.

## Handover, placement, and fees

Handover states are `CANDIDATE_SUBMITTED`, `COMPANY_ACCEPTED`, `INTERVIEWING`, `OFFER_SENT`, `OFFER_ACCEPTED`, `JOINING_CONFIRMED`, `HANDOVER_READY`, `HANDOVER_COMPLETE`, `PLACEMENT_CONFIRMED`, `REPLACEMENT_PERIOD_ACTIVE`, and `PLACEMENT_CLOSED`.

Placement confirmation is a company action. It records joining date, checklist, fee eligibility/calculation, currency, invoice state, replacement-period end, disputes, credits, and refunds. Fees are eligible according to contract rules—not merely because a candidate was submitted. After handover, agency views are reduced to authorized placement and billing data.

Agency reporting must expose submission volume, placement rate, quality/scorecard results, response time, fees, and SLA targets without disclosing company-private feedback. Companies may see only candidates and stages explicitly marked `COMPANY` or `BOTH`.

## Non-functional and security requirements

- Every state change and sensitive download is auditable.
- Agency, company, candidate, job, contract, and submission scopes are enforced server-side.
- Consent revocation immediately blocks future agency candidate access.
- No agency endpoint may expose unrelated company employee data.
- Company-owned jobs, offers, onboarding, and employment records remain company-controlled.
- API and UI tests must cover cross-agency, cross-company, consent, contract, suspension, duplicate, offer, handover, and replacement boundaries.

## Acceptance evidence

The repository implementation includes API integration tests, boundary tests, retention/legal-hold tests, migration graph checks, a guarded MySQL upgrade/downgrade rehearsal, frontend typecheck/build scripts, and browser suites. Provider credentials, hosted CI, container deployment, and production smoke evidence remain deployment-specific acceptance gates.
