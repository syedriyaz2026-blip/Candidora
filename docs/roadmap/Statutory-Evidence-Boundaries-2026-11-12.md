# Statutory evidence boundaries — 2026-11-12

Ready for the coordinated preview/checkpoint. Scope is frozen. No commits, deployment, government calls, legal/rate changes, shared model/schema edits, migrations, or MySQL tests were performed in this slice.

## Findings and implemented behavior

- PF remains a local workflow: `UPLOADED` / `VALIDATION_FAILED` → `WORKING_GENERATED` → `CHALLAN_READY` → `PORTAL_SUBMISSION_READY`. There is no implemented government `FILED` or verified-payment transition. A challan's `READY_FOR_PAYMENT` is preparation, not payment evidence.
- Portal-ready and validation-failed batches previously disappeared from statutory pending work. Both now remain in the tenant-scoped pending queue. Running local to-do processing does not certify filing, payment, or uploaded documents.
- PF detail/list/activity/challan/preparation-action/pending projections now explicitly include `local_only: true`, `filing_status: UNVERIFIED`, `payment_status: UNVERIFIED`, `government_filing_verified: false`, and `provider_payment_verified: false`.
- Generate-working, challan preparation, and portal-ready POSTs accept the existing absent/empty body, but reject extra filing/payment/acknowledgement claims with 422 before mutation. Generic PF imports also reject reserved status/evidence claims instead of silently reporting a successful commit.
- Legacy central dispatch directly invoked endpoint functions, bypassing their FastAPI permission dependencies. All 43 supported operations now explicitly enforce the canonical target permission, including document reads/mutations, organization changes, reports, and imports. Legacy configuration upload-template and report-preview dispatch also enforce the target permissions. Existing outer alias permissions remain required.
- PF UI separates local preparation, government filing, and payment. The dashboard displays pending PF evidence, supports refresh, and shows an unavailable pending queue with an error when access fails.
- One-time approval, local fees, invoice reconciliation, and generic employee document uploads do not certify a PF filing. A document named `ACKNOWLEDGEMENT` is not batch-linked filing proof. Existing one-time invoice validation rejects `PAID`; no government filing transition was added.

## Exact files in this slice

- `backend/api/statutory.py` — verification projections, strict preparation claims, pending states, legacy permission enforcement.
- `frontend/src/components/PfBatchPanel.tsx` — distinct preparation/filing/payment presentation.
- `frontend/src/components/StatutoryDashboardPanel.tsx` — pending evidence presentation, refresh and errors.
- `frontend/src/components/StatutoryEvidence.test.tsx` — three new UI regressions.
- `tests/test_statutory_evidence_boundaries.py` — 25 new API regressions.
- `tests/test_hr_platform.py` — only the existing portal-ready exact-response assertion updated for four additive verification fields.
- `docs/roadmap/Statutory-Evidence-Boundaries-2026-11-12.md` — this report.

Other agents' existing work, including shared models/schema and interview/support migrations, was preserved.

## Validation outcomes

All backend runs used separate named in-memory SQLite databases through `TEST_DATABASE_URL`; the shared MySQL database was not used.

- `pytest tests/test_statutory_evidence_boundaries.py -x -q --tb=short`: **25 passed**. Covers permission bypasses through both alias families, protected document storage remaining unchanged, authorized import compatibility, rejected claims without state mutation, generic acknowledgement and local invoice non-certification, pending readiness, validation failures, and tenant isolation.
- `pytest tests/test_payroll_statutory_connectivity.py tests/test_hr_platform.py -k 'statutory or pf_' -q --tb=short`: **47 passed, 1 failed initially**, solely because the old test asserted an exact response without the additive fields. Updated that assertion; reran `test_pf_monthly_batch_upload_and_working_generation`: **1 passed**. Thus all **48 selected existing checks** have passing outcomes; the entire selection was not rerun after that assertion-only correction.
- `npm test -- src/components/StatutoryEvidence.test.tsx src/components/PayrollStatutory.test.tsx`: **10 passed across 2 files** (3 new + 7 existing). Confirms the bodyless portal-ready request still works with additive responses, both verification columns stay unverified, portal-ready remains pending after refresh, and inaccessible queues are not shown as zero. Existing correction, export, fee/invoice, payroll, and employee-PF UI behavior passes unchanged.
- `npm run typecheck`: **passed**.
- Ruff on the API and both touched backend test files: **passed**. Scoped `git diff --check`: **passed**.

Initial new-test issues were corrected: statutory document upload correctly returns 201, and shared UI badges normalize status labels to lowercase. Existing framework/datetime deprecation warnings remain. Main's earlier full-suite snapshot may retain the old exact-response assertion; no production changes followed the scope freeze.

## Residual gaps

There is still no verified provider integration, authorized government submission, or batch-linked acknowledgement upload/review workflow. Consequently these APIs cannot legitimately mark a batch FILED or payment verified, and portal-ready remains pending. This is explicit local preparation, not a completed filing capability. No browser end-to-end run or migrated-database run was performed for this schema-free slice; the coordinated main run owns those checks. Future canonical permission changes must also update the legacy dispatch map.
