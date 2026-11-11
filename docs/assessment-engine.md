# Candidora assessment engine

This document records the implementation boundary for the universal role catalogue and the interview/assessment workflow.

## What is persisted

- `universal_industries`, `universal_job_families`, `universal_job_roles`, aliases, and role versions provide the A–W catalogue and custom-role resolution.
- `universal_subject_categories`, `universal_subjects`, topics, subtopics, skills, and role mappings connect every role to assessable knowledge areas.
- `universal_experience_levels` stores the supported experience bands instead of embedding them in UI code.
- `assessment_templates`, sections, role/difficulty/experience mappings, and scoring rules store reusable assessment policy.
- `question_bank`, versions, fingerprints, validation/approval records, rubrics, options, usage history, inventory targets, and generation jobs provide the question lifecycle.
- `interview_questions` is the immutable per-session assignment snapshot. Candidate responses, scores, consent records, proctoring sessions/incidents, and HR reviews are separate audit-ready records.

## Workflow

1. A job is attached to a canonical or custom universal role when it is created/imported or when an assessment session starts.
2. HR configures difficulty, experience level, question count, duration, passing score, sections, reviewers, human review, and consent-based proctoring on the interview workflow.
3. Approving an application authorizes the first active round. The candidate must grant the required interview and AI disclosures before starting.
4. Starting a session snapshots validated, role/subject-matched questions and records candidate-scoped usage history. A candidate cannot receive a question already used for that role.
5. Responses are accepted only for the active candidate-owned session, scored on the server, and linked to the immutable question assignment.
6. Completion is idempotent, closes proctoring, stores section/overall results, creates the evidence report, and routes the session to human review when configured.
7. Hiring users can review responses, scores, evidence, and proctoring incidents only within their company or agency boundary.

The supplied A–W catalogue is present as 23 industry families and 706 source labels. Eight labels normalize to an existing canonical title, leaving 698 unique canonical role records without dropping any source label; each source title is retained as an alias.

## Honest inventory rule

The catalogue seed creates the complete role/subject/mapping inventory and `1,000`-question targets for every role/subject/difficulty bucket. It does not create fake validated questions. Coverage reports expose the real validated count and gap. A generation request is queued as a durable job; it must remain blocked until an approved generation provider is configured and its output passes the duplicate, validation, and approval lifecycle.

Run the idempotent catalogue seed after migrations:

```powershell
.venv\Scripts\python scripts\seed-universal-catalog.py
```

## Security boundary

- Candidate endpoints expose prompts and response state only; reference answers, rubrics, semantic fingerprints, and proctoring review evidence are not returned to candidates.
- Company and agency review endpoints require the hiring-side tenant boundary and the appropriate role/membership.
- Admin question-bank mutation requires `assessment.manage`; read-only coverage requires `assessment.read`.
- Consent, device readiness, proctoring incidents, question assignments, response submissions, and review decisions are appended to interview/audit records.
- Government filing or AI-provider completion is never claimed locally without provider evidence or an uploaded acknowledgement.

## Verification

The focused checks are:

```powershell
pytest -q tests/test_migration_graph.py tests/test_route_contracts.py tests/test_marketplace.py tests/test_universal_assessment.py
npm --prefix frontend run typecheck
npm --prefix frontend test -- --run
```

The complete repository test suite remains the release gate. A green test run proves the local workflow and authorization contract; production readiness still requires configuring the approved AI, notification, storage, calendar, and compliance providers and running their integration checks.

## Error correction log — 11 November 2026

- Fixed question creation passing duplicate difficulty/experience arguments to the model constructor. The API now creates, normalizes, versions, and approves questions successfully; duplicate submissions return 409.
- Candidate round projections omit private question configuration. Assessment reads require an active, unexpired session; expired sessions cannot be restarted, and assignments returned by the read endpoint are persisted.
- Pending evaluations, recorded audio awaiting evaluation, and empty assessments have no final score or qualification result. Completion routes them to review even if automatic completion was configured. Fully evaluated answers retain weighted scoring and unanswered questions retain their zero contribution.
- Replaced the 180-character PDF truncation with wrapped, paginated reports. Plain code/text is preserved; only the HTML endpoint strips markup. Reports retain PDF 1.4 compatibility and page numbers. Built-in WinAnsi fonts preserve unsupported characters as visible Unicode escapes.
- Fixed import ordering and made OpenAPI exports deterministic by sorting keys. No database schema changes were needed for these fixes; the configured database and migration graph both report `cj12345678901`.
- Updated the company panel test to configure the default first round created by the job API, avoiding a duplicate `(job_id, position)` fixture.

Validation evidence: the initial assessment/domain/migration/route set passed 14 tests. The broader marketplace/company/security/API run passed 66 tests and identified the panel fixture and PDF-header failures. After correction, the final targeted run passed all 8 tests, including both failures, six assessment/report regressions, review authorization, and weighted scoring. This covers 83 distinct backend tests across the runs; the entire backend suite was not rerun in this pass. All 30 frontend tests passed; the production build and all 15 public SEO route checks passed. Ruff, Python compilation, and `git diff --check` passed. First and last pages of the generated three-page PDF were visually checked with Poppler.
