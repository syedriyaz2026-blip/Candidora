# Agency and Recruiter Portal — Implementation Plan

## Delivered in this increment

1. Add first-class sourcing, consent-request, formal-submission, placement, and fee records.
2. Add verification profile/update/submit endpoints and the operational dashboard.
3. Add agency candidate workspace, candidate-facing consent decisions, and agency placement views.
4. Enforce company-job application visibility by active contract, accepted job share, and granted consent.
5. Prevent agencies from issuing official offers for company-owned jobs.
6. Add company placement/joining/handover confirmation and contract-based fee calculation.
7. Add frontend panels for sourcing, consent requests, submissions, placements, and candidate decisions.
8. Add an Alembic migration and boundary tests for the new records.

## Follow-up implementation phases

### Phase 2 — Commercial operations

- Contract edit/version workflow and company-side contract creation.
- Invoice generation against the existing billing provider with tax, currency, payment, credit, and refund events.
- Replacement-period worker that closes eligible placements and raises replacement/dispute tasks.
- Finance-only views with candidate-document exclusion.

### Phase 3 — Collaboration and reporting

- Context-bound agency/company/candidate conversations with attachment retention rules.
- Recruiter assignment UI with client/job/candidate scopes and manager approvals.
- Recruiter scorecards, response-time metrics, submission quality metrics, and client SLA reports.
- Company-visible pipeline projection with explicit stage visibility.

### Phase 4 — Hardening and release gates

- MySQL migration rehearsal and rollback test.
- Cross-tenant authorization matrix and property-based isolation tests.
- Resume/download audit review and retention-job integration.
- Browser tests for consent approval, company offer issuance, joining confirmation, and handover.
- Production provider, container, and hosted-CI release gates.

## Verification commands

```powershell
py -3.13 -m compileall -q backend
$env:TEST_DATABASE_URL='sqlite:///file:candidora-test?mode=memory&cache=shared&uri=true'
py -3.13 -m pytest tests/test_marketplace.py tests/test_company_agency_boundary.py tests/test_agency_portal_completion.py -q
Set-Location frontend
npm run typecheck
npm run build
```
