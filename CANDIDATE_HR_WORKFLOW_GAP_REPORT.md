# Candidate-to-HR workflow gap report

## Coverage already present

Candidate profile, resume and application records exist. Applications can move through review, interview, offer and onboarding. Candidate consent records are job/application scoped. Accepted offers create onboarding cases, and onboarding retains application/offer links before employee creation.

## Gaps

1. Candidate profile and candidate lifecycle status are both present, but the prompt's full status vocabulary is not normalized into one shared status catalogue.
2. HR pipeline stages are configurable per job, but a tenant-wide workflow builder with reusable versioned stage/task/approval definitions is incomplete.
3. Candidate-to-HR, candidate-to-recruiter, interviewer and hiring-manager edges were previously inferred from several tables rather than queried from a common relationship history.
4. Employee conversion is implemented for accepted offers/onboarding, but payroll/attendance activation remains policy/configuration dependent and requires production parity tests.

## This pass

The new `EntityRelationship` ledger records cross-module edges with relationship type, scope, actor, consent reference, validity, revocation and tenant/agency ownership. It complements rather than replaces applications, interviews, offers and onboarding.

## Acceptance tests still required

- Direct candidate application through HR to employee.
- Agency submission with granted consent and job-specific representation.
- Multiple agency duplicate detection and attribution.
- Offer acceptance, onboarding review, employee creation and role handoff.
- Cross-company and cross-agency access denial for candidate documents and messages.
