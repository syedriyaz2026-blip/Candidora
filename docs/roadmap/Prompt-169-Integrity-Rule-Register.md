# Prompt 169 — Integrity Rule Register

| ID | Rule | Severity | Detection | Safe disposition |
|---|---|---:|---|---|
| INT-169-001 | Every agency membership references an existing user and agency; `(agency_id,user_id)` is unique | P1 | FK/duplicate query | Report; obtain owner decision before merge |
| INT-169-002 | Every application references an existing user and job and respects its uniqueness rule | P1 | FK/duplicate query | Report; preserve history until reviewed |
| INT-169-003 | Interview rounds, sessions, reports, and reviews reference the intended application/round | P1 | FK and cross-entity query | Report; no automatic reassignment |
| INT-169-004 | Notification deliveries reference a notification and obey channel/idempotency rules | P1 | FK/duplicate query | Report; do not resend or delete automatically |
| INT-169-005 | Resume versions and parse attempts reference an existing resume | P1 | FK query | Report; preserve parse history |
| INT-169-006 | Resume metadata has an expected storage object | P1 | Bounded metadata-to-file existence check | Flag for manual recovery; never delete metadata automatically |
| INT-169-007 | A task target resolves to a supported existing record when its kind is relational | P2 | Kind-specific checker | Quarantine/repair only under an approved workflow |
| INT-169-008 | Audit actor references and event context remain explainable | P1 | FK and policy review | Preserve audit rows; define retention before changes |
| INT-169-009 | Unreferenced files are not presumed disposable | P1 | Requires inventory plus policy | Quarantine and review; no deletion |

Rules are diagnostic assertions. A finding can be caused by an in-flight transaction, historical migration, retention policy, or a model limitation. The register therefore records evidence and classification rather than authorizing repair.
