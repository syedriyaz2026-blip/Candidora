# Module connectivity audit — 2026-11-11

This is a working-tree inventory of the existing Candidora modules, their React surfaces, and their bounded backend operations. It is not a deployment report, provider certification, or confirmation that every capability in the master development directive is implemented. The coordinating agent will append final integration evidence below.

**Result: 27 catalogue modules; 19 with partial operational UI; 8 with catalogue descriptions only for their specialized workflows. No module is classified as fully operational solely from catalogue membership or relationship edges.** The eight descriptor-only modules are M11, M12, M13, M14, M20, M22, M23, and M25.

## Discovery relationships and operational integration

The catalogue seed creates 27 categories and 27 services, plus generic subservice, feature, workflow, task, and deliverable nodes. Those generated child nodes describe requested or planned scope. A workflow node is not evidence of an executable workflow; a deliverable node is not evidence that an export or document can be produced.

The relationship seed creates **702 directed `CONNECTED_TO` edges**: `27 × 26`, with one edge in each direction between every pair of distinct modules. This is an enterprise discovery graph. It establishes catalogue adjacency, not live data exchange, shared operational records, domain authorization, background event handlers, provider connectivity, or end-to-end execution. A service has 52 incoming/outgoing discovery edges representing 26 other services; edge totals must not be reported as integration counts.

`DEPENDS_ON` edges represent explicitly declared design dependencies between known catalogue services. They do not prove that the dependency is implemented, enforced during activation, or automatically activated. References such as `identity` and `workflow-engine` are declared supporting capabilities, not additional operational modules invented by this audit.

Public relationship projections now identify `CONNECTED_TO` as `DISCOVERY_ONLY`, identify dependency edges as `DECLARED_DEPENDENCY`, and return `operational_integration_verified: false`. This means the graph provides no verification of integration; it does not negate separately evidenced bounded operations. Read-time normalization also replaces historical integration-sounding rationale and arbitrary relationship metadata, so correcting the public meaning does not require reseeding. Private/inactive related services and private child nodes are excluded. Coverage's `fully_connected` field means graph completeness only.

Operational evidence must instead identify an existing screen, the API it invokes, the domain records/state transition it operates on, its permission and tenant boundary, and the checks that were actually run. The table below inventories source-visible operations. It does not substitute for the final cross-role, browser, migration, or provider verification evidence.

## Discovery and customer activation surfaces

Public marketing remains the discovery surface. The static marketing manifest is a publishing artifact, not an authority for tenant entitlements or provider readiness. Public APIs remain available at `/api/service-catalog`, `/categories`, `/{slug}`, and `/{slug}/relationships` under that prefix.

The coordinating agent has wired the customer catalogue into the authenticated application at `/service-catalog` and `/service-catalog/:slug`. This is the intended route policy for delivery; anonymous rendering support inside the component does not require a public application route. The page uses existing shared UI and styles for search, module filters, details, available-screen links, declared capabilities, relationships, activation, and entitlement history. It labels operational gaps and displays actual loading, empty, error, and server-returned status states.

`GET /api/service-catalog/me/entitlements` resolves the current user/organisation/agency subscriber server-side. `POST /api/service-catalog/{service_id}/activate` requires `catalog.activate`, a matching scoped permission, a valid subscriber, a current active/trial subscription, and an active public service. `catalog.read` governs the separate coverage endpoint; discovery does not need that permission.

Activation accepts an empty body/object or `{ "region": "IN" }`. The only supported preference is an optional two-letter alphabetic region, normalized to uppercase. It is not a validated statutory jurisdiction or a provider configuration. Extra properties, including tenant identifiers, permissions and arbitrary configuration objects, are rejected. Activation records an entitlement; it does not provision a workspace, invoke a provider, execute declared workflows, collect the catalogue's declared documents, satisfy their approvals, or grant domain permissions. Those boundaries remain with the relevant domain APIs.

Subscription dates, including future periods and trial expiry, are checked. New/reactivated entitlements expire at the current subscription period or earlier trial deadline. Responses distinguish recorded status from effective expiry, subscription requirements, subscriber inactivity, or service unavailability. Duplicate activation returns the existing entitlement/configuration. Reactivation refreshes the actor, configuration and expiry, preserves audit metadata, and writes an audit event. The unique subscriber/service constraint guards duplicate records.

## Inventory of all 27 modules

**Partial UI** means an implemented bounded surface exists, sometimes shared with another module. It does not mean the entire declared service is complete. **Catalogue only** means there is no dedicated operational implementation for the specialized workflow identified here; adjacent generic tools are called out separately. All 27 share catalogue discovery and entitlement recording.

HR panels are selected through local tab state. `/hr` is a real route; paths such as `/hr/payroll` or `/hr/registers` are not asserted by this inventory.

| Code and module | Classification | Existing operational UI / source evidence | Absent scope and external integration limits |
|---|---|---|---|
| M01 Recruitment & Talent Acquisition | Partial UI | `/jobs`, `/applications`, `/company`, `/agency`; job discovery/publishing, applications, hiring reviews, offers, onboarding, partner submissions and assessment surfaces. `Jobs.tsx`, `Company.tsx`, `Agency.tsx`, `CandidatePortal.tsx`. | The full catalogue recruitment scope is not implemented by activation. External background verification, international recruitment providers and every declared sourcing capability require separate implementation/verification. |
| M02 Staffing & Workforce Solutions | Partial UI, shared HR functions | `/hr` → People; employee project assignments/removal, transfers and release records. `EmployeeProjectPanel`, `EmployeeTransferPanel`, `EmployeeReleaseWorkflowPanel`. | No complete staffing deployment, bench, utilization forecasting, replacement or redeployment workspace. Project assignments alone do not establish staffing/payroll integration. |
| M03 HRMS & Employee Management | Partial UI | `/hr`, `/people/self-service`; employee directory/profile, organisation, onboarding/confirmation, documents, approvals, transfers, exits and employee self-service. `HR.tsx`, `EmployeeSelfService.tsx` and their panels. | The full declared lifecycle and every jurisdiction-specific policy are broader than the implemented screens. Employee/offer handovers remain permission- and state-gated. |
| M04 Payroll Management | Partial UI | `/hr` → Salary & payroll; salary structures, payroll runs/calculation/review, adjustments, flexi allocations, advances, loans, formulas, registers, payslips and exports. `PayrollRegister`, `PayrollAdjustmentPanel`, `PayrollLoanPanel`, `PayrollServicePanel`, PF panels. | Export generation, approval or local paid status is not evidence of provider-executed bank payment. Full reconciliation, provider settlement and every declared statutory calculation need independent evidence. |
| M05 Statutory & Labour Law Compliance | Partial UI | `/hr` → Compliance and Salary & payroll; statutory configuration, law details, locations, holidays, financial-year controls, reviews, one-time statutory operations and PF batches/downloads. `StatutoryConfigurationPanel`, `StatutoryControlsPanel`, `OneTimeStatutoryPanel`, `PfBatchPanel`, `PfBatchDownloadsPanel`. | Local calculations, ECR/challan preparation and readiness checks are not verified government portal filing or payment. Only implemented, configured rules have operational coverage; no universal legal-compliance claim. |
| M06 Statutory Register Automation | Partial UI | `/hr` → Compliance, Salary & payroll and Reports; register/upload-template configuration, payroll register, report catalogue; statutory preview/export APIs. `StatutoryConfigurationPanel`, `PayrollRegister`, `ReportCatalogPanel`, `backend/api/statutory.py`. | No complete mapping, approval, validation, error recovery and reprocessing UI for every declared register and jurisdiction. A generic REGISTER configuration is not a complete register automation engine. |
| M07 Vendor & Contractor Management | Partial UI | `/hr` → Audit; vendor register creation, review, finalization, activities and comments. `VendorAuditPanel`, `/api/vendor-audits` operations. | No complete contractor employee deployment, monthly verification, vendor invoicing, payment or procurement workspace. No external vendor verification/payment provider is certified here. |
| M08 Audit Management | Partial UI | `/hr` → Audit; vendor audit activities, decisions, comments and finalization; separate HR audit logs and exports. `VendorAuditPanel`, `AuditExportButton`, vendor-audit APIs. | No complete planning, scheduling, auditor allocation, corrective-action, re-audit and closure workspace across all declared audit types. Transaction audit logs are not audit case management. |
| M09 Client & Corporate Account Management | Partial UI | `/company`, `/companies`, `/hr` → Organization; company profiles, organisation details and client/agency contracts. `Company.tsx`, `CompanyDetailsPanel`, company/agency contract controls. | No complete corporate service-delivery, establishment allocation, renewals or account profitability workspace. Catalogue adjacency does not connect these records to every other module. |
| M10 Agency & Recruitment Partner Management | Partial UI | `/agency`; agency membership, assignments, jobs, consented submissions, placements, contracts, invoice records and workflow controls. `Agency.tsx`, agency/company workflow panels and APIs. | Local invoicing/payment records do not verify payment-provider settlement. Agency verification and client collaboration remain governed by their own permissions and lifecycle checks. |
| M11 GCC & Nano-GCC Management | Catalogue only | Catalogue description and entitlement recording. Generic company/HR tools exist separately. | No dedicated feasibility study, location strategy, GCC setup, Nano-GCC delivery or BOT-transition operations workspace. No cross-border delivery/provider capability is established. |
| M12 Global & International Recruitment | Catalogue only | Catalogue description and entitlement recording. General recruitment screens are available separately. | No dedicated country-rule, visa/work-permit, immigration, relocation or expatriate operations workspace. General hiring does not establish mobility-provider or immigration integration. |
| M13 Training & Learning Management | Catalogue only | Catalogue description and entitlement recording. Hiring assessment/question-bank screens are a separate bounded domain. | No course delivery, trainer/learning-path management, learning attendance or training certification workspace. Hiring assessments are not an LMS. |
| M14 Apprenticeship Management | Catalogue only | Catalogue description and entitlement recording. | No apprenticeship-specific agreements, eligibility, training plans, stipend processing or reimbursement workspace. No verified NAPS/NATS/government portal integration. |
| M15 Attendance & Workforce Management | Partial UI | `/hr` → Attendance & leave, `/people/self-service`; attendance/import, shifts/copy, time tracking, clocking, leave policies, requests, calendar and balance operations. `AttendanceImportPanel`, `AttendanceShiftPanel`, `TimeTrackerPanel`, `SelfServiceClockPanel`, leave panels. | No verified biometric/device, GPS or geofence connection. A local import or Prohance-labelled control is not evidence of a live external provider connection. Full scheduling/utilization coverage remains limited to existing operations. |
| M16 Performance & Talent Management | Partial UI | `/hr` → Performance; cycles, employee reviews, review queue and editing. `PerformanceReviewQueue`, `PerformanceReviewEditor`. | No complete OKR, 360-degree, competency, succession, promotion and talent analytics suite. Generic review records do not establish all those workflows. |
| M17 Employee Benefits & Insurance | Partial UI | `/hr` → People; insurance provider/policy/sum-insured fields, family details and local insurance finalization. `EmployeeBenefitsPanel`. | Local coverage records/finalization are not insurer enrolment confirmation. No verified insurer connector or complete claims, reimbursement, renewal and eligibility workspace. |
| M18 Finance, Accounting & Billing | Partial UI | `/billing`, `/agency`, `/company`, `/hr` → People; platform subscriptions/invoices, agency billing records, company invoice actions and purchase orders. `Billing.tsx`, `CompanyAgencyInvoiceActions`, `PurchaseOrderPanel`, billing/agency APIs. | No general ledger or full accounting, GST, reconciliation, profitability and cash-flow suite. Paid checkout and payment settlement require independently verified providers; catalogue activation does not purchase a paid plan. |
| M19 Contract & Document Management | Partial UI | `/hr`, `/company`, `/agency`; employee document upload/review and company/agency contract records. `EmployeeDocumentUploadPanel`, `ComplianceDocumentEditor`, company/agency contract controls. | No verified e-signature provider or full legal notice/case-management suite. Storing or approving a contract does not demonstrate electronic signature execution. |
| M20 IT, Offshore & Managed Services | Catalogue only | Catalogue description and entitlement recording. HR employee assets and project assignments are adjacent tools, not a managed-services delivery workspace. | No specialized offshore/managed-service delivery, incident/problem/change management, project SLA or technology service billing workspace. No cloud/service-provider integration is established. |
| M21 Outplacement & Career Transition | Partial UI, shared candidate tools | `/resumes`, `/jobs`, `/applications`; resumes, discovery, matching/application tracking. `Workspace.tsx`, `Jobs.tsx`, candidate surfaces. | No dedicated employer outplacement programme, coaching/counselling workflow or programme outcome management. Shared job-search tools do not establish that broader service. |
| M22 Patient Support Programme | Catalogue only | Catalogue description and entitlement recording. | No patient enrolment, clinical programme/case, appointment, adherence or patient education workspace. No healthcare/provider integration or clinical workflow is established. |
| M23 Zoho Consulting & Business Applications | Catalogue only | Catalogue description and entitlement recording. | No verified Zoho connector, migration or application integration, nor a consulting delivery workspace. Listing Zoho product names does not establish product or provider capability. |
| M24 CRM, Sales & Business Development | Partial UI | `/admin/leads`; enquiry capture, filtering, lead status, assignment, follow-up, communication activity and conversion to existing records. `LeadCRM.tsx`, `/api/admin/leads`. | Lead pipeline status is not a complete opportunity, proposal/quotation, commission or sales forecasting suite. External CRM/email/call synchronization is not inferred. |
| M25 Customer Support & Knowledge Management | Catalogue only | Catalogue description and entitlement recording. Existing messaging/notifications are separate communication tools. | No dedicated support ticket routing, SLA/escalation, knowledge-base publishing, feedback or voice-assistant workspace. Messaging is not a service desk. |
| M26 Business Intelligence & Analytics | Partial UI | `/dashboard`, `/hr` → Reports, `/admin/platform`; recruitment dashboards, workforce/attendance reports, report catalogue and platform metrics. `Dashboard.tsx`, `ReportCatalogPanel`, `PlatformAdministration.tsx`. | No unified BI coverage, forecasting or executive reporting across all 27 modules. Data from descriptor-only services cannot be assumed to exist. |
| M27 AI Agents & Autonomous Business Operations | Partial UI | `/automation`, `/scheduler`, `/admin/platform/workflows`; bounded job automation, schedules, task history and workflow inspection. `Operations.tsx`, `PlatformModules.tsx`. | No autonomous execution of every catalogue service. Providers, permitted tools, human approval, validation, usage and audit gates must be verified per actual task. A catalogue feature or graph edge does not grant an agent a tool. |

## Billing subscriber alignment

Only `_get_subscriber_info` in `backend/api/billing.py` is changed by the catalogue contributor in this follow-up. It now calls the catalogue subscriber resolver so billing and activation share exactly the same scope selection:

1. Agency account/role context, plus applicable platform administration context, considers active non-null agency memberships in stable creation/ID order.
2. If none exists, an owned agency supplies the agency scope. An orphaned membership with `agency_id = null` cannot mask ownership or a later valid membership.
3. An agency actor with neither active membership nor ownership receives 403 instead of silently selecting a personal subscription.
4. Organisation context remains organisation-scoped, including suspended organisations; subscriber validity is a separate check. A suspended organisation does not silently turn into a personal billing account.
5. Other users retain their personal scope. Selecting a scope does not create membership rows, assign roles or grant billing management.

The existing invoice permissions, `can_manage` response field and current-period usage filtering are preserved. Ownership-only scope resolution does not change `can_access_agency` or `_require_subscription_management`: an owner without a membership may still receive `can_manage: false` under those existing checks. Any authorization-policy change there belongs to the main billing owner and needs separate evidence; the resolver must not create membership or bypass those checks as a side effect.

## Contributor scope and evidence handoff

The catalogue contributor owns the service catalogue projections/API, the new authenticated service catalogue page and its tests. This follow-up is limited to the billing resolver, a separate billing-scope regression file, and this audit document. No provider, operational module or external connector was invented to make the catalogue appear complete. Other working-tree changes and the untracked marketing site were preserved.

The coordinating agent reports the private catalogue route/navigation is wired and public discovery remains on the marketing surface. Existing source visible during this audit also includes work in candidate onboarding/sharing, company/agency finance and handover, payroll/statutory controls, employee self-service, assessment administration, and lead CRM. Their source-visible bounded surfaces are represented in the inventory above. No separate contributor completion reports or provider certification were supplied to this audit; their final test results and delivery decisions belong in the final evidence section.

The existing [product expansion current-state audit](Candidora-Product-Expansion-Current-State.md) also records implemented calendar ICS export and Google/Microsoft OAuth/event adapters, provider-dependent email delivery, and configurable object storage/scanning foundations. These are existing supporting mechanisms, not newly invented services or proof of successful live provider execution. That audit explicitly leaves live provider authorization/delivery and production storage/scanner verification open. Preserve those distinctions when adding final evidence.

Catalogue checks completed before this follow-up:

- `tests/test_service_catalogue.py`: 24 tests passed using `.venv` Python and the isolated shared-memory SQLite database specified below.
- `frontend/src/pages/ServiceCatalogue.test.tsx`: 8 tests passed.
- Scoped TypeScript compilation for the catalogue page/tests passed.
- Ruff for the catalogue Python files and tests, and scoped `git diff --check`, passed.
- Full-application TypeScript validation had a contemporaneous unrelated fixture error in another contributor's payroll test. This is historical evidence, not the final build status; main must record the final combined result.

Billing follow-up checks use:

```powershell
$env:TEST_DATABASE_URL='sqlite:///file:catalogue_agent?mode=memory&cache=shared&uri=true'
.\.venv\Scripts\python.exe -m pytest tests/test_billing_subscriber_scope.py tests/test_crm_billing_connectivity.py -q --tb=short
.\.venv\Scripts\python.exe -m ruff check backend/api/billing.py tests/test_billing_subscriber_scope.py
```

The new scope tests cover ownership without membership, orphan/null membership, active-member precedence and ordering, revoked/missing agency scope, organisation scope, personal/admin fallback, endpoint consistency with catalogue scope, and preservation of recruiter billing restrictions. The existing CRM/billing regression file also checks main's invoice permissions, `can_manage`, and current-period usage behavior.

**Billing follow-up result: 16 tests passed (13 new subscriber-scope cases and 3 existing CRM/billing cases); Ruff passed.** The run used the exact isolated database configuration above. Framework/deprecation warnings remained; no test failed. No frontend/shared-file edits, commit or deployment were performed in this follow-up.

## Final integration evidence — main owner

Pending coordinating-agent additions:

- Final working-tree/revision identity and contributor scope/results.
- Combined backend suite, frontend suite, TypeScript/build and migration outcomes.
- Browser/role verification of authenticated catalogue navigation and activation errors/status.
- Final policy/result for agency ownership without membership and billing management authorization.
- Any independently verified external provider integrations, with exact operations and evidence; otherwise retain the limits above.
- Deployment/release decision and remaining owned gaps. No deployment is implied by this document.

## Coordinating-agent integration evidence

The current working tree was checked after all available contributor slices were merged in place. The following checks passed:

- Frontend TypeScript compilation: `npm run typecheck`.
- Frontend unit/component suite: **97 tests passed across 18 files**.
- Frontend production build and SEO post-build validation: **15 prerendered public routes validated**.
- Backend integration/regression selection: **63 tests passed** on an isolated shared-memory SQLite database.
- Agency/company regression selection after optional-interview-report handling: **5 tests passed**.
- CRM, billing scope, interview continuity, candidate journey, employee connectivity, payroll/statutory connectivity, and company/agency finance regressions were included in the focused audit runs.
- Browser E2E final gate: **10 tests passed**. This includes candidate registration and lifecycle, company/agency recruitment, HR attendance and leave, CRM/billing/catalogue module connectivity, realtime session security, outreach, and responsive dark-theme checks.

The final gate ran against a fresh isolated SQLite database with migrations and demo seed data. No live payment, government filing, email, SMS, biometric, insurer, e-signature, or other external provider action was performed or represented as complete.
- `git diff --check` passed for the audited worktree.

Cross-module fixes included candidate sharing and onboarding handoff, role-specific interview workflow configuration, accepted-offer-to-employee navigation, agency/company API-backed tabs, payroll/PF correction and import persistence, tenant-scoped platform administration, CRM assignment/follow-up/conversion controls, invoice access protection, current-period usage filtering, and authenticated service-catalogue discovery/activation.

The audit is not a claim that every catalogue promise is implemented. The eight catalogue-only modules remain explicitly listed above. Provider-dependent payment settlement, government filing, biometric/device attendance, insurer/e-signature/verification connectors, and the dedicated retry-attempt migration remain delivery blockers or external verification items. Interview retries currently preserve the original attempt and reject closed-session reauthorization; creating a distinct historical attempt requires the planned unique-constraint migration before it can be enabled safely.
