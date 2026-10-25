# Workforce Analytics Implementation Plan

This plan expands the existing Candidora HR platform into a privacy-first workforce analytics product. It covers the requested ProHance-style capabilities without copying proprietary implementation, branding, or private APIs.

## Product boundary

The platform will support organization-scoped workforce data collection, work sessions, attendance, productivity rules, work output, workflow queues, analytics, assets, dashboards, reports, integrations, privacy, audit, and operations.

The web application remains the control plane. Endpoint collection is a separate visible, signed, consent-based desktop agent. The agent must never collect passwords, keystrokes, clipboard content, private messages, or screen contents by default.

## Delivery order

### Phase 0 — Foundation and governance

- Tenant isolation and organization hierarchy
- Employee, manager, HR, IT, privacy, auditor, and administrator roles
- Granular permissions and department/team scope
- Privacy notices, consent, retention, correction, export, and deletion flows
- Audit events for permissions, policies, corrections, exports, and sensitive views
- Metric dictionary and formula versioning
- Shared tables, filters, date ranges, data freshness, empty states, and exports

### Phase 1 — Work-time MVP

- Device registration and revocation
- Desktop agent health and policy status
- Session start/end, lock/unlock, idle, offline, and reconnect events
- Idempotent event ingestion with validation and replay protection
- Work-session reconstruction with uncertainty flags
- Attendance, shifts, schedules, breaks, timesheets, and corrections
- Employee self-view and manager/team summaries

### Phase 2 — Productivity and output

- Application catalog and configurable categories
- Optional domain classification with explicit policy approval
- Productive, non-productive, idle, unknown, and excluded time
- Versioned rules and effective dates
- Targets, output records, quality, rework, and throughput
- Work-item imports and reconciliation

### Phase 3 — Workflow operations

- Workflow definitions and versions
- Queues, allocation, priorities, assignments, deadlines, and SLAs
- Pause/resume/reassign/reopen transitions
- Turnaround time, queue time, processing time, quality checks, and escalations
- Workload balancing and operational reports

### Phase 4 — Analytics, assets, and reporting

- Trend, distribution, capacity, context-switching, utilization, and target reports
- Role-based dashboard builder
- Scheduled reports and asynchronous exports
- Device, software, license, lifecycle, and cost views
- Integration connections, mappings, sync history, retries, and errors

### Phase 5 — Advanced and optional capabilities

- Explainable anomaly detection and forecasting
- Capacity and staffing recommendations
- What-if analysis
- Optional screen capture only after separate legal, policy, security, and consent approval
- AI insights only with human review; no automatic discipline, termination, or ranking

## Access model

| Role | Scope |
| --- | --- |
| Employee | Own profile, own sessions, own attendance, corrections, and permitted personal reports |
| Team lead | Authorized direct team summaries and approvals |
| Manager | Authorized teams and employee summaries; no unrestricted raw exports |
| HR / workforce analyst | Attendance, work-time, policy, and approved workforce analytics |
| Operations manager | Queues, workload, SLA, throughput, and capacity |
| IT asset manager | Devices, software, licenses, and agent health |
| Privacy officer | Consent, requests, retention, access history, and governance |
| Tenant administrator | Organization configuration and scoped access administration |
| Auditor | Explicitly authorized read-only audit information |
| Platform administrator | Restricted cross-tenant operational administration |

Aggregate access must not automatically grant raw event access or bulk export access.

## Non-negotiable safeguards

- Missing data is never silently treated as zero activity.
- Unknown activity remains unknown until classified by an approved rule.
- Every metric stores its source period and calculation-rule version.
- Raw events and derived sessions remain distinguishable.
- Corrections require a reason and are auditable.
- Managers cannot approve their own corrections where separation of duties applies.
- Employees can see and dispute their own attendance and calculated records.
- Collection policies show what is collected, why, who can view it, and retention duration.
- The endpoint agent is visible, signed, revocable, and uninstallable.
- No stealth monitoring, credential capture, keylogging, clipboard capture, or default screen recording.

## Acceptance gates

1. Cross-tenant reads, exports, and background jobs are denied.
2. Duplicate or delayed events do not double-count time.
3. Out-of-order events produce a deterministic result or an uncertainty flag.
4. Policy changes preserve historical calculations and rule versions.
5. Unauthorized users cannot view, export, correct, or delete sensitive records.
6. Offline agent queues recover without silent loss or duplication.
7. Reports identify measured, imported, estimated, corrected, incomplete, and unknown data.
8. Failed jobs and integrations are visible, retryable, and audited.
9. Retention and deletion requests produce verifiable evidence.
10. Security, privacy, performance, and recovery tests pass before production enablement.

## Current status

The existing HR Command Center contains the employee lifecycle, attendance, leave, payroll, compliance, performance, approvals, audit, and first monitoring view. The next build slice is Phase 0 data contracts and Phase 1 device/session foundations; advanced collection and analytics must not be enabled before the governance gates are implemented.
