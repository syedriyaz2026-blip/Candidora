# Disaster Recovery Runbook

## Common controls

Declare an incident owner, record time/scope, preserve logs and backup metadata, stop unsafe writes only with authorization, and never print secrets or personal content. Confirm every recovery target before connecting. Stop if the destination is not disposable and positively identified.

## Database unavailable

Check `/api/health`, `/api/ready`, DB service and approved backup inventory. Do not reset or recreate the database. Restore only to an approved isolated/recovery target, validate migrations, aggregate relationships, auth, ownership, and readiness, then obtain release approval before service restoration.

## Resume storage unavailable

Check `STORAGE_PATH` availability and DB references. Recover encrypted files plus the matching encryption key/config to an isolated path. Compare manifest checksums and missing/unexpected references. Verify synthetic decryption and ownership before reopening access.

## Deployment failure

Stop promotion, preserve release/migration evidence, check schema compatibility, and use the approved prior artifact only when compatible. Validate liveness/readiness and synthetic candidate/agency/admin boundaries. Never assume code rollback reverses schema changes.

## Accidental data modification

Identify bounded scope, preserve audit evidence, stop further writes only when authorized, and select targeted correction or point-in-time restore through the data owner. Do not overwrite unrelated valid records.

## Credential/key loss

Identify dependent data and services. Use approved escrow/rotation procedures; do not generate a replacement encryption key and assume old files remain readable. Validate with synthetic encrypted files before recovery.

## Suspected backup compromise

Restrict access through approved operators, preserve access evidence, invalidate affected backup credentials if authorized, assess trust of the backup chain, and require a clean artifact plus key/config validation before restore.
