# Backup and Recovery Readiness

**Date:** 2026-10-04  
**Status:** UNVERIFIED / REQUIRED BEFORE PRODUCTION

## Data that requires recovery coverage

- MySQL relational data, migrations, audit events, task state, notifications, and account records.
- Encrypted resume files and any future interview/evidence files under configured storage.
- Encryption keys and deployment configuration metadata, held separately from backups.
- Provider configuration metadata without exposing plaintext secrets in ordinary exports.

## Current evidence

The repository contains deployment guidance, encrypted file storage, and read-only manifest tools. No configured backup service, backup schedule, retention policy, key escrow procedure, restore log, or isolated restore result exists yet. Existing application and local MySQL data were not touched during this audit.

Before an approved backup, generate and retain a manifest beside the backup artifact:

```powershell
python scripts/create-storage-manifest.py D:\approved-storage D:\backup\storage-manifest.json
python scripts/verify-storage-manifest.py D:\isolated-restore D:\backup\storage-manifest.json
```

The verifier reports missing, changed, and unexpected objects without decrypting or modifying storage. An `ok` result is evidence for file integrity only; it is not a restore or recoverability certification.

## Required recovery procedure

1. Provision encrypted, access-controlled database and file backups.
2. Store encryption-key recovery material separately with documented operator access.
3. Define RPO/RTO targets and retention/legal deletion rules.
4. Restore database, encrypted files, keys, and configuration into a separate isolated environment.
5. Run migrations only as part of a reviewed restore plan; verify counts, ownership, file decryption, exports, login, health, worker state, and tenant isolation.
6. Record restore duration, failures, operator approvals, and rollback steps.
7. Repeat on a scheduled cadence and alert on backup age or restore-test age.

Until this drill is completed, recoverability must remain unverified.
