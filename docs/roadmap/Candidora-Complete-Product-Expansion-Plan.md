# Candidora Complete Product Expansion Plan

This document turns the requested feature list into an implementation sequence. Features are grouped by dependency so new screens do not outrun authorization, data integrity, or operational safety.

## Phase 0 — Release foundation

**Goal:** make every later feature safe to operate.

- Staging environment with isolated MySQL, Redis, uploads, and secrets
- Production backup and restore drill
- Deployment rollback procedure
- Error tracking, slow-query monitoring, queue monitoring, storage alerts
- Feature flags and maintenance mode
- CI gates for backend, frontend, migrations, accessibility, and browser workflows
- Two-factor authentication, email verification, session history, recovery flow
- Consent, retention, export, deletion, and audit policies

Acceptance: a staging release can be deployed, restored, rolled back, and observed without touching production data.

## Phase 1 — Candidate foundation

**Goal:** make the first candidate journey clear and complete.

- Guided first-login onboarding: profile, resume, role preferences, first match
- Resume parsing review and correction
- Resume versions and comparison
- Match explanation with matched, missing, unknown, and stale indicators
- Saved jobs, recent jobs, company watchlist, and saved searches
- Search alerts and application reminders
- Application timeline with explicit state history and personal notes
- Follow-up reminders and interview preparation workspace
- Candidate privacy center, export, pause mode, and account controls

Acceptance: a new candidate can reach a trustworthy first match and understand the next action without training.

## Phase 2 — Agency foundation

**Goal:** make agency recruitment operationally useful.

- Agency onboarding and verification
- Team invitations and role permissions
- Recruiter workload dashboard
- Candidate ownership and internal notes
- Candidate consent tracking
- Candidate duplicate detection and bulk import
- Talent pools and shortlist sharing
- Client organization accounts and hiring-manager access
- Agency pipeline board with bulk status actions
- Structured rejection reasons and candidate feedback

Acceptance: an agency can create a job, assign a recruiter, review candidates, schedule an interview, and preserve an auditable history.

## Phase 3 — Interviews and offers

**Goal:** make the hiring decision workflow consistent.

- Calendar synchronization and timezone-safe availability
- Scheduling, rescheduling, cancellation, and reminders
- Interview panel assignment
- Configurable scorecards and evaluation forms
- Feedback deadlines and escalation alerts
- Consent-aware recording or evidence attachments
- Offer approval, comparison, response, and audit workflow

Acceptance: every interview and offer has a visible owner, status, decision evidence, and next action.

## Phase 4 — Discovery and matching

**Goal:** improve relevance without introducing unsupported AI claims.

- Saved searches, alerts, similar jobs, and recent views
- Duplicate job grouping and freshness indicators
- Company verification and source reliability indicators
- Salary, location radius, work authorization, experience, and employment filters
- Search history and zero-result analysis
- Skill-gap suggestions
- Match score versioning and feedback-based evaluation
- Query-plan measurements before cursor pagination or a search service

Acceptance: candidates can explain why a job appeared and agencies can measure which sources produce qualified applicants.

## Phase 5 — Communication and insights

- Notification preferences by category
- Digest schedules, quiet hours, grouped notifications, and retry visibility
- Email/SMS/WhatsApp adapters only after consent and provider verification
- Candidate funnel, source, recruiter workload, and time-to-hire analytics
- Search conversion and match-quality analytics
- In-app help, changelog, feedback, and role-specific dashboards

Acceptance: users can control communication and operators can diagnose workflow drop-off without exposing personal content.

## Phase 6 — Trust, safety, and scale

- Malware scanning and quarantine
- Job authenticity checks
- Suspicious-login detection
- Immutable or tamper-evident audit archive
- Distributed rate limits
- Object storage and signed downloads
- Queue partitioning and worker backpressure
- Database connection, latency, and storage capacity controls
- Localization, regional formatting, and accessibility regression automation

Acceptance: the system has measurable security, privacy, reliability, and capacity controls before public scale.

## Implementation rules

1. Every feature receives an owner, data model, authorization rule, API contract, UI state model, regression test, and rollback path.
2. Candidate and agency tenants remain isolated in database queries and cached data.
3. Resume contents, passwords, tokens, private notes, and sensitive analytics never enter ordinary logs or screenshots.
4. Matching remains explainable and versioned; no autonomous rejection or fabricated submission success is introduced.
5. External side effects such as email, calendar, SMS, application submission, and deletion require explicit confirmation, idempotency, and durable status.
6. New schema changes are tested against an isolated MySQL database before deployment.

## Immediate implementation slice

The next code slice should implement the candidate onboarding state model, application timeline presentation, agency pipeline board improvements, notification preferences, saved-search persistence, and their authorization/regression tests. These features provide the largest user-visible improvement while building reusable primitives for later phases.
