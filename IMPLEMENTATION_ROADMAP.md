# CANDIDORA implementation roadmap

## Completed in the repository

1. Repository audit and domain inventory.
2. Candidate consent, agency shares, agency submissions, placements and contract-bound attribution.
3. Company/HR recruitment workflows, interviews, offers, onboarding and employee links.
4. RBAC, tenant scope helpers, privacy, audit, notifications and employee lifecycle foundations.
5. Universal taxonomy and assessment foundations in the current working tree.
6. Cross-module `EntityRelationship` ledger, tenant-aware API and focused regression coverage.

## Next implementation slices

### P0 — integrate the ledger into writes

Emit relationship edges transactionally from direct applications, agency submissions, recruiter assignments, interview panel assignments, offer approval, onboarding conversion, placement confirmation and staffing deployment.

### P0 — authorization matrix

Expand resource/action/scope checks across legacy organization, position, assigned-job and assigned-employee endpoints. Add cross-tenant and cross-agency API tests for every relationship query.

### P1 — workflow builder

Normalize reusable workflow versions, stages, transitions, tasks, approvals, deadlines and notification rules. Keep existing applications pinned to their original version.

### P1 — workforce providers

Add staffing provider, client deployment, payroll employer, attendance source and contract renewal entities with the same tenant/agency/audit conventions.

### P2 — frontend relationship workspace

Add graph-aware relationship history panels to Candidate, Agency, Company and HR surfaces, with redaction and reasoned empty/error states.

### P2 — production verification

Run MySQL, Redis/Celery, object storage, backup/restore, concurrency, load and external-provider gates.

## Definition of done

No feature is marked complete until its database migration, API authorization, frontend integration, audit evidence, focused tests and regression results are present.
