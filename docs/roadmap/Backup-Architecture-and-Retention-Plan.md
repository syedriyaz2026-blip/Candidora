# Backup Architecture and Retention Plan

## Current state

No repository-configured backup service, schedule, destination, immutable retention, key escrow, integrity log, or alert route exists. Docker volumes persist local MySQL, Redis, and uploads for development, but persistence is not backup coverage.

## Required design

Back up MySQL data and encrypted upload storage together, with encryption at rest, separate access credentials, protected transport, immutable/append-only retention where supported, and metadata containing creation time, source environment, schema revision, size, checksum, and operator. Store encryption-key recovery material separately from both application and data backups. Do not place values in source or reports.

Schedule and retention require business approval. Proposed starting points only: daily full database/file backup, more frequent database recovery logs where MySQL infrastructure supports them, and a restore drill at least quarterly. These are proposals, not achieved RPO/RTO or policy.

Retention must cover active data, deletion requests, audit records, temporary files, and backup copies. Legal/privacy retention periods are not established by this repository and require owner approval.
