# Recruitment and job-search analysis — 2026-11-04

## Scope reviewed

Candidate job discovery, public job visibility, application creation and submission, matching, offers, agency/company posting, interview offer gates, outreach delivery guards, schedules, and worker retry/cancellation paths were traced across API routes, services, models, and focused tests.

## Confirmed issues and implemented corrections

| Area | Confirmed behavior | Correction | Verification |
| --- | --- | --- | --- |
| Public job lifecycle | A job past its application deadline was absent from the public list but remained available through direct detail and candidate job routes; a candidate could create an application for it. | Applied the same deadline/expiry/ignored-state predicates to public list, detail, candidate detail, similar jobs, and application creation. | `test_closed_deadline_is_enforced_by_all_public_job_routes` |
| Similar-job discovery | Similar jobs only considered published agency jobs, excluding valid active states and company postings. | Reused the shared public states and included both agency and company postings with lifecycle guards. | `test_similar_jobs_include_active_company_postings` |
| Source filtering | Selecting a configured discovery source still mixed every public marketplace job into the result. | Public jobs are omitted when a source filter is active because marketplace postings have no candidate-owned `JobSource`. | `test_source_filter_does_not_mix_in_unsourced_public_jobs` |
| Company-owner job list | A company user's own published posting appeared once as an owned job and again as a public job, inflating `total`. | Excluded the current user's owned records from the public branch before pagination/merge. | `test_company_owner_job_list_does_not_duplicate_its_public_posting` |
| Job URL deduplication | Editing an agency/company job URL did not update its fingerprint, allowing a duplicate posting at the edited URL. Company checks were also scoped to a per-user `Company` row instead of the organization. | Recompute fingerprints on edits, reject conflicting URLs, and scope company duplicate checks to the organization. | `test_company_job_url_change_updates_deduplication_key` plus focused company tests |
| Offer expiry | A candidate could accept a `SENT` offer after its expiry. | Reject decisions for expired offers while preserving the pending offer state. | `test_candidate_cannot_accept_expired_offer` |
| Company offer correction | The endpoint advertised support for pending offers but always repeated the `INTERVIEW_APPROVED -> OFFER` transition, so correcting a sent offer failed with 409. It also lacked the agency flow's pending-interview gate, UTC normalization, and candidate notification. | Make correction idempotent at the application transition, block offers while interview rounds remain pending, normalize dates to UTC-naive storage, and create a deduplicated candidate notification. | `test_company_can_correct_pending_offer_without_duplicate_transition` |
| Offer date validation | `OfferInput` required the acceptance deadline to be after the employment start date, rejecting the conventional deadline-before-start sequence. | Removed the inverted cross-field restriction while retaining timezone requirements. | `test_offer_acceptance_deadline_may_precede_employment_start` |
| Public location search | `%` and `_` were treated as SQL wildcards instead of literal user input. | Escaped wildcard characters consistently with other public search fields. | Static route review and focused regression suite |
| Multi-agency context selection | The intended oldest active agency membership was tested using two rows whose default timestamps could tie, leaving the assertion dependent on generated UUID ordering. | Gave the regression distinct timestamps and asserted the ordering precondition; production selection already uses `(created_at, id)` as a stable tie-break. | `test_multiple_agency_memberships_use_deterministic_context` |
| Company requirements editor refresh | After creating a job, the postings table refreshed but the independently queried skill-requirements editor remained empty until a page reload. | The editor now consumes the parent job query, so the newly created job is selectable without a remount or reload. | Focused component regression passed 2/2; the browser journey confirmed the option appears immediately. |
| Company requirements mutation | The requirements editor used the default `POST` method against a `PATCH`-only endpoint, producing HTTP 405 and leaving edits unapplied. | The UI now sends `PATCH`; the component regression asserts URL, method, payload, and reload. | Focused component regression passed 2/2; final browser journey rerun pending below. |
| Browser fixture isolation | An arbitrary E2E base URL could create remote accounts before the local fixture rejected its database, and one cleanup failure could skip later accounts. | Require a loopback base URL, run database/environment preflight before registration, allow only `.runtime/dev.db` or `.runtime/tests`, require disposable unshared tenants, cap helper processes, and attempt/aggregate every cleanup. | Fixture safety suite passed 4/4 (production, wrong database, non-fixture email, and foreign-owned job). |

## Verification record

- New recruitment lifecycle suite: all tests passed against an isolated SQLite shared-memory database.
- Deterministic multi-agency context regression: passed in isolation after removing the timestamp tie.
- Focused recruitment regression set (`test_recruitment_lifecycle.py`, company posting, email, AI matching, and filtered extended API tests): passed.
- Recruitment fixture safety suite: 4/4 passed against its own named SQLite shared-memory database.
- Modified backend modules compile with `py_compile`.

## Remaining production evidence

- MySQL concurrency behavior for application transitions and duplicate posting races still needs a representative concurrent run.
- Redis/Celery multi-worker recovery and live provider delivery remain environment gates; no external email or calendar side effect was executed.
- The complete role/resource authorization matrix, especially which company roles may make hiring decisions, needs an explicit product policy before narrowing permissions.
- The clean November 6 browser journey passes with unique disposable company, agency and candidate actors. It verifies UI job creation, immediate requirements refresh, PATCH persistence, fixture approval, UI publication/pause/resume, public visibility, candidate application submission and agency advancement with visible status changes. Fixture approvals/moderation are setup steps rather than evidence of an admin UI workflow. The bounded helper and all cleanup steps completed successfully. Evidence: `.runtime/nov6-recruitment.log` and employer screenshots under `.runtime/screenshots`.
