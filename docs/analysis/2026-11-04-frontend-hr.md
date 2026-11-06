# Frontend HR and employee self-service analysis — 2026-11-04

## Scope reviewed

- `frontend/src/pages/HR.tsx`, `frontend/src/pages/EmployeeSelfService.tsx`, and `frontend/src/hr/*`.
- HR, payroll, leave, statutory, monitoring, forms, employee lifecycle, exit, document upload, and self-service components used by those pages.
- Corresponding FastAPI route methods and response shapes in `backend/api/hr_foundation.py`, `backend/api/people.py`, `backend/api/forms.py`, `backend/api/statutory.py`, and `backend/api/vendor_audit.py`.
- Shared responsive styles used by HR metric and split layouts.

## Confirmed issues and fixes

| Area | Confirmed issue | Implemented correction |
| --- | --- | --- |
| API integration | Multiple forms relied on `send`'s default `POST` while their backend routes require `PUT` or `PATCH`. These workflows returned 405 instead of saving. | Aligned methods for employee profile/reporting/benefits/PF/checklists, performance reviews, leave administration, payroll components, dynamic forms, retention, statutory configuration, HR approvals, and self-service profile updates. |
| Exit workflow | Final-settlement report used `POST` against a `GET` route and discarded the report. | Load the report through `api` with `GET` and render the returned report type as status feedback. |
| Leave administration | Status filter state was ignored; decisions did not refresh the queue. | Bind status to the report query, default to the actionable pending queue, use `PUT`, and reload after decisions. |
| Monitoring privacy | Attendance-only mode still sent `work_sessions` in `allowed_signals`. | Derive allowed signals from collection mode, disable the idle threshold when work sessions are off, and add policy-load retry UI. |
| Conditional rendering | Four `visible` panels still rendered on every HR tab, cluttering unrelated screens. | Return `null` when hidden for leave administration, employee detail operations, vendor audit, and final settlement. |
| Initial data load | `HRWorkspace` requested almost every domain endpoint on first render, including data for inactive tabs. | Defer tab-specific queries until their tab is selected while retaining the employee list needed by the header and shared selectors. |
| Self-service reliability | Initial reload failures could not be retried, reload errors were swallowed, and leave end dates could precede start dates in the browser. | Added a retry state, propagated reload errors, constrained/validated leave dates, exposed busy button labels, and localized activity dates. |
| Accessibility | HR tabs did not expose selected state or keyboard tab navigation. | Added an accessible tablist label, `aria-selected`, roving `tabIndex`, button type, and Arrow/Home/End navigation with focus movement. |
| Responsive layout | `metric-grid`, `metric-card`, and `split-grid` were used throughout HR but had no CSS definitions, causing mobile metrics to run together. | Added responsive card/grid styles with token-based colors, value wrapping, and a single-column split layout below 720px. |
| File performance/usability | File uploads built base64 one byte at a time; bulk ZIP upload could submit without choosing an employee. | Added chunked `fileToBase64`, reused it for document/spreadsheet upload, and required an employee in the bulk upload form. |
| Hidden network work | The retention editor queried even when its tab was hidden. | Gate the query on `visible`, consistent with other HR panels. |
| Statutory approval | One-time projection approval relied on `send`'s default `POST`, but the backend accepts `PUT`. | Send the approval with explicit `PUT` and cover the interaction with a contract regression test. |

## Frontend/backend method-contract sweep

- Parsed **275** direct `send(...)` / `api(...)` frontend call sites and compared normalized literal/template paths with **678** FastAPI router registrations.
- **267** calls matched automatically. Eight exceptions were manually adjudicated: two confirmed method mismatches and six scanner exceptions caused by query-string concatenation, bounded dynamic resource names, generated `register_resource` routes, a multi-segment payroll route, and the intentional `/broken` API test.
- The two confirmed mismatches were the one-time statutory projection approval (`POST` default versus backend `PUT`, corrected here) and Agency recruitment workflow save (`POST` default versus backend `PUT`, corrected by the Agency owner). No scanned call remains unclassified, and both confirmed mismatches are fixed.
- Limitation: static normalization verifies direct `send` / `api` calls and the currently bounded dynamic values; it cannot prove request paths constructed through a future indirect wrapper or an unconstrained runtime string without executing that flow. The current dynamic Outreach values were manually traced to `contacts`, `email-templates`, and `answer-bank` and their generated GET/POST/PUT/DELETE routes.

## Regression evidence

- `npm test -- --run src/hr/contracts.test.tsx`: **6 passed**. Covers payroll `PUT`, employee profile `PATCH`, filtered admin leave `PUT`, attendance-only monitoring signals, final-settlement report `GET`, and one-time statutory approval `PUT`.
- `npm test -- --run src/hr/contracts.test.tsx src/ui.test.tsx`: **11 passed** before the final report case was added; the targeted suite then passed with **5 passed**.
- `npm run typecheck`: **passed** after the HR fixes.
- `npm test`: **18 passed** at the earlier HR checkpoint; the settled shared/frontend run subsequently passed **21 tests**. These are overlapping checkpoints, not additive test counts; the integrated verification record contains the latest combined result.
- `npm run build`: **passed**; Vite production bundle completed with 2,284 modules transformed.
- The post-refinement full browser suite passed **8 tests**, including company registration, employee setup, leave-policy creation, self-service attendance/leave submission, balance persistence after reload, and mobile overflow. Root inspected the latest employee mobile screenshot after visible labels and shared form spacing were added; controls and cards are readable and the off-canvas sidebar is fully closed.

## Completion criteria for this scope

- All confirmed frontend/backend HTTP method mismatches found in the reviewed HR components are corrected.
- Hidden HR panels no longer render on unrelated tabs.
- Tab-specific data remains unfetched until needed.
- Self-service attendance and leave retain their existing labels and backend payload structure, with added validation and retry behavior.
- Monitoring mode cannot silently enable work-session collection when attendance-only is selected.
- HR tabs expose selected state and support keyboard movement.
- HR metric and split layouts remain readable at mobile widths.
- Targeted contract tests and strict TypeScript pass.

## Remaining verification boundaries

- The local browser flow runs against SQLite and does not prove MySQL concurrency or live provider behavior.
- The stale Vite process after the dependency upgrade was restarted; the canonical `http://localhost:28778` browser run passes. Built nginx/PWA, device-agent integration, and production operations remain separate gates in the integrated verification record.
