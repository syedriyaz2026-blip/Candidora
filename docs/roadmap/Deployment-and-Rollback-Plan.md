# Deployment and Rollback Plan

**Date:** 2026-10-04  
**Status:** DESIGN READY / EXECUTION UNVERIFIED

## Release sequence

1. Confirm backup freshness and restore-test status.
2. Build and scan locked backend/frontend images.
3. Validate production secrets, HTTPS origin, secure cookies, DB/Redis endpoints, storage permissions, and separate migration/runtime principals.
4. Run the one-shot migration job against the approved target with an operator-approved forward migration plan.
5. Start API, worker, scheduler, Redis, and frontend with health/readiness gates.
6. Run smoke checks for login, API health/readiness, job listing, candidate/agency authorization, queue heartbeat, and notification state.
7. Monitor errors, latency, queue age, DB connections, disk, heartbeat, provider failures, and backup age.

## Rollback criteria

Initiate rollback or traffic isolation for migration failure, repeated API 5xx, failed health/readiness, tenant-isolation failure, queue corruption, missing heartbeats, unsafe provider ambiguity, or loss of required storage access.

Application rollback must be schema-compatible. Database rollback is not an automatic response; use a reviewed forward migration or restore procedure after preserving evidence and approvals.

## Current implementation evidence

- Compose orders migration before API/worker/scheduler and gates frontend on API health.
- Backend and frontend images are defined and non-root runtime behavior is configured.
- Local Compose configuration renders successfully.
- No deployment, rollback, live ingress, hosted CI, or restore drill was executed in this audit.

