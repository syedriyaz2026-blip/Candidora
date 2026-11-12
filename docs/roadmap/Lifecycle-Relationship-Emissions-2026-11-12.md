# Canonical lifecycle relationship emissions — 2026-11-12

Original slice: `backend/services.py`, `backend/candidate_lifecycle.py`, `backend/lifecycle_relationships.py`, `tests/test_lifecycle_relationships.py`, and this report. Callback-gap follow-up changes only the relevant hooks in `backend/api/people.py`, the relationship helper, focused tests, and this report. The main owner's existing import formatting is preserved. No relationship-engine, shared-model, schema, migration, or frontend changes; no commits or deployment.

## Recorded facts

| Canonical transition | Ledger evidence |
|---|---|
| `create_application` creates a new direct Application | Candidate `CREATED` Application, scoped to its Job, with the Job's organization. Source: `DIRECT_APPLICATION` / application ID. This records preparation, not submission or employer receipt. Existing-application returns and agency-consent preparation emit nothing. |
| HR creates the canonical Employee through offer conversion or approved-case employee creation | Candidate and Application `SCOPED_TO` that exact Employee immediately, even when the candidate is already ONBOARDING or EMPLOYEE. Source: `ONBOARDING_CASE` / case ID; organization scope comes from matching job/case/employee records. The existing lifecycle-event hook remains supported. |
| HR activates that same Employee | Reuses the identity edges and adds Employee `EMPLOYED_BY` Organization only with an ACTIVE employee, accepted offer, and approved/completed case with every required item accepted/completed. Emission does not depend on a candidate status change. |

The emitter validates candidate/application/offer/case/employee foreign-key lineage. Status text or caller metadata cannot invent an employee. Upstream permission and organization gates remain authoritative; no authorization is derived from the graph. No roles, memberships, consent grants, agency relationships, or profile/contact/document data are created by these helpers. Agency visibility is not inherited from job agency IDs.

## Transactions and replay

No helper commits. Source-derived uniqueness keys contain the lifecycle namespace inside SHA-256 and remain exactly 64 hexadecimal characters. A nested savepoint handles a competing unique-key insert without rolling back the caller. Replays reuse existing source edges, including revoked history, without reactivation. Tests exercise real SQLite savepoint release, DBAPI transaction state, fresh-session reads after outer rollback, downstream failure, partial edge failure, and stale-read duplicate recovery. MySQL column DDL is compiled for width compatibility; no live MySQL execution is claimed.

## The three people.py callback gaps closed

- `convert_offer_to_employee`, `create_employee` with an approved accepted-offer case, and `complete_onboarding` now invoke an employee-specific emitter before the caller's commit. It constrains the query to the exact employee ID and does not create lifecycle events or change business state.
- Conversion preserves an existing EMPLOYEE candidate status. Existing status events occur only for actual transitions; direct emission and replay add none. Original accepted-offer, HR approval, authorization, organization, and duplicate-request checks remain intact (repeated creation/completion requests remain 409).
- Tests cover both creation routes, early links without premature EMPLOYED_BY, activation reusing the employee and edge IDs, already-ONBOARDING/EMPLOYEE candidates, and post-emission endpoint failures. Fresh SQLite sessions verify employee/case/state/ledger/event/grant rollback, followed by successful retries.
- Standalone/imported employees without canonical accepted-offer/case lineage remain excluded. No generic employee guesses, historical backfill, external submission, or all-pairs discovery graph was added.

## Residual alternate activation path found on inspection

The `EMPLOYEE_CONFIRMATION` approval branch in `backend/api/hr_foundation.py` sets an ONBOARDING employee to ACTIVE for an approved CONFIRM recommendation without calling either lifecycle relationship helper. This can leave a canonically linked employee without EMPLOYED_BY; the normal onboarding-completion endpoint subsequently rejects the already-ACTIVE employee. This is a source-inspection finding, not an additional runtime test result. That approval route is outside the three owned `people.py` hooks and was not changed. Closing it requires its own canonical-lineage and approval-policy review; generic employees must still not acquire inferred links.

## Validation

Accepted original slice: **69 passed, 7 warnings in 202.57 seconds**. Final callback-gap follow-up: **63 passed, 5 warnings in 120.04 seconds**.

Final command: `.venv/Scripts/python.exe -m pytest tests/test_lifecycle_relationships.py tests/test_employee_connectivity.py tests/test_candidate_lifecycle.py tests/test_candidate_journey_regressions.py --tb=short --disable-warnings`.

Isolated database: `TEST_DATABASE_URL=sqlite:///file:onboarding_callback_gap_20261112_first?mode=memory&cache=shared&uri=true`. Ruff passed for `backend/api/people.py`, `backend/lifecycle_relationships.py`, and `tests/test_lifecycle_relationships.py`; scoped `git diff --check` passed. Only SQLite was used for runtime tests. The main owner's MySQL migration rehearsal and full-suite results are separate and were not touched or claimed here.
