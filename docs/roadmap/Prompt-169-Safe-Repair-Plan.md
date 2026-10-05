# Prompt 169 — Safe Repair Plan

Repair is approval-gated and evidence-led.

1. **Diagnostic:** rerun the finding against an isolated target, capture identifiers and timestamps, and confirm tenant ownership.
2. **Non-destructive recovery:** restore or quarantine an artifact, regenerate a derived parse result, or requeue a task only when the operation is deterministic and separately approved.
3. **Business-record repair:** merge memberships, alter workflow state, or remove records only with an explicit owner decision, audit entry, and rollback plan.
4. **Destructive action:** no automatic deletion, cascade, truncation, migration, or “orphan cleanup” is authorized by this diagnostic.

For a missing resume file, preserve the `Resume` row, restrict downstream use if policy requires, locate an approved backup or re-upload, and record the outcome. For duplicate memberships, compare role and tenant history before choosing a survivor. For stale derived data, regenerate into a new version and retain the prior evidence. For task targets, repair only after confirming the target kind and idempotency.

Every approved change needs before/after evidence, actor, reason, tenant scope, and rollback or recovery instructions. A failed repair must not be retried blindly.
