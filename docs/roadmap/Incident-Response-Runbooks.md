# Incident Response Runbooks

These procedures match the current Windows local environment. Replace local commands with approved staging/production commands only after the target is identified and authorized. Preserve logs and timestamps. Never print `.env`, cookies, tokens, resume contents, or email bodies.

## Common first response

Record time, symptom, affected component, recent change, and request/task ID. Check `Get-Process`, `Get-NetTCPConnection -LocalPort 5177,8177,13367,16387`, the relevant `.runtime/*-error.log`, and `Invoke-WebRequest http://127.0.0.1:8177/api/health`. Use `/api/ready` for dependencies. Escalate before changing data or credentials.

## Frontend unavailable

Symptoms: browser cannot load the UI. Check port 5177, frontend runtime log, and `npm run build`. Restart through `scripts/start-local.ps1` only after recording the failure. Verify the login shell and API reachability. Roll back a release if the prior known-good build is available and the failure began with that release.

## Backend unavailable

Symptoms: UI loads but API requests fail. Check port 8177, API error log, `/api/health`, and `/api/ready`. Inspect the exception category and recent changes. Restart the API through the existing script; verify health, readiness, login, and a read-only authenticated page. Escalate repeated crashes.

## Database unavailable

Check `/api/ready`, MySQL port 13367, and the database service logs. Confirm migration state without changing it. Follow the approved DB recovery plan and verify a connection before resuming work. Never drop, reset, truncate, or recreate the application database as an automatic response.

## Authentication failures

Check status codes, request IDs, cookie security/origin settings, and recent auth changes. Do not log passwords or tokens. Review audit records for suspicious patterns. Revoke or rotate credentials only with authorization; preserve evidence and escalate suspected compromise.

## Resume processing failure

Record task ID and sanitized error category. Check upload size/type, encrypted storage path, parser logs, and task state. Retry only a failed, idempotent task. Verify the resume record and file remain consistent. Escalate malformed or suspicious uploads for security review.

## Worker or queue stalled

Check worker heartbeat, task lease age/status, scheduler heartbeat, Redis port 16387, and worker logs. Recover expired leases through the existing scheduler logic after confirming no worker is still processing the task. Restart one component at a time and verify no duplicate side effect. Escalate if broker evidence is absent.

## Notification backlog

Inspect notification delivery status, age, attempts, and provider errors. Do not resend uncertain email outcomes blindly. Pause or review retries when a provider may have accepted a message. Verify in-app delivery separately and use the manual fallback documented by the product owner.

## External job provider unavailable

Check source adapter health, timeout/error category, rate limits, and last successful fetch. Disable or defer the affected source while preserving existing jobs. Use manual import or another approved source. Do not mark failed fetches as successful.

## Email provider authentication failure

Check sanitized SMTP error category and configuration presence, without printing values. Disable email delivery or leave it pending according to product policy; in-app notifications remain the fallback. Rotate credentials only with authorization and verify using a controlled non-production recipient.

## Disk or storage exhaustion

Check `Get-PSDrive`, `.runtime` volume usage, and recent upload/parser errors. Stop growth through approved retention controls, preserving evidence. Expand or clean only under an approved policy. Verify readiness and a controlled upload after recovery.

## Failed deployment

Stop promotion. Record release identifier, migration state, health/readiness results, and logs. Use the approved rollback plan only when the prior artifact and database compatibility are known. Never run a destructive migration rollback or delete data as an improvised fix. Verify health, readiness, auth, tenant isolation, and worker state after recovery.

## Suspected data exposure

Contain the affected route, integration, or credential only with authorization. Preserve audit/log evidence, request IDs, and timestamps. Assess tenant scope and affected records without copying sensitive content into logs. Revoke/rotate credentials through the approved owner, notify the security/data-protection owner, and complete a post-incident review before reopening access.
