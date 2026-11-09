# Agency and Recruiter Portal — Implementation Plan

## Delivered implementation

1. Add first-class sourcing, consent-request, formal-submission, placement, and fee records.
2. Add verification profile/update/submit endpoints and the operational dashboard.
3. Add agency candidate workspace, candidate-facing consent decisions, and agency placement views.
4. Enforce company-job application visibility by active contract, accepted job share, and granted consent.
5. Prevent agencies from issuing official offers for company-owned jobs.
6. Add company placement/joining/handover confirmation and contract-based fee calculation.
7. Add frontend panels for sourcing, consent requests, submissions, placements, and candidate decisions.
8. Add an Alembic migration and boundary tests for the new records.
9. Add immutable contract versions, company-side contract drafts/revisions, invoice lifecycle actions, replacement reconciliation, finance projections, recruiter assignments, scorecards, SLA metrics, company pipeline projections, scoped messages, attachment metadata, retention purge, and sensitive-download audit events.
10. Add frontend workflows for company contract creation, agency assignments, invoice actions, metrics, company-visible pipelines, and bounded conversations.

## Completion audit

### Phase 2 — Commercial operations — delivered

- Contract edit/version workflow and company-side contract creation: `ClientContractVersion`, `/api/agency/client-contracts/{id}/revision`, `/api/company/client-contracts`, and `/api/company/client-contracts/{id}/revision`.
- Invoice generation and lifecycle events: `AgencyInvoice`, agency/company invoice routes, tax/currency fields, payment, credit, refund, void, and provider-event storage.
- Replacement-period reconciliation: `reconcile_replacement_periods()` plus the agency reconciliation endpoint; the worker can call the same idempotent service.
- Finance-only projections: agency and company invoice views omit candidate documents and enforce tenant ownership.

### Phase 3 — Collaboration and reporting — delivered

- Context-bound agency/company/candidate conversations with bounded participants, attachment metadata validation, retention dates, and legal-hold-aware purge.
- Recruiter assignment UI/API with client/job/candidate scopes and manager approvals; recruiter submissions and consent requests require approved assignments.
- Scorecards, response-time and quality metrics, and client SLA configuration/reporting.
- Company-visible pipeline projection using explicit `COMPANY`/`BOTH` stage visibility and redacted candidate fields.

### Phase 4 — Hardening — delivered locally

- MySQL migration rehearsal/rollback script: `scripts/check-migrations.py`, guarded to the local `jobagent_test` database.
- Cross-tenant authorization and portal boundary tests, including invoice, assignment, message, consent, and pipeline isolation.
- Resume/download audit events and message retention purge with legal-hold preservation.
- Existing browser suite plus new API integration coverage for consent, offers, joining, handover, and the completed portal operations.

The remaining release gates are environment-dependent: run the browser suite against a provisioned application, connect the selected invoice provider, and complete hosted CI/container/production smoke checks. Those are deployment acceptance activities, not unimplemented portal behavior.

## Verification commands

```powershell
py -3.13 -m compileall -q backend
$env:TEST_DATABASE_URL='sqlite:///file:candidora-test?mode=memory&cache=shared&uri=true'
py -3.13 -m pytest tests/test_marketplace.py tests/test_company_agency_boundary.py tests/test_agency_portal_completion.py tests/test_agency_portal_operations.py -q
Set-Location frontend
npm run typecheck
npm run build
\.venv\Scripts\python.exe scripts/check-migrations.py
```
