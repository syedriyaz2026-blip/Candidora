# Business Continuity and Recovery Gaps

## Single points of failure

Local file storage, the relational database, encryption key/configuration, absent centralized monitoring, absent backup destination, unverified broker/provider services, and unknown release target are recovery dependencies. The local polling worker avoids requiring Redis in development, but does not provide production continuity evidence.

## Highest-priority remediation

1. Provision approved encrypted DB and file backups with separate key/config recovery.
2. Assign database, storage, security, and incident owners.
3. Approve proposed RPO/RTO by data category.
4. Execute an isolated restore drill and checksum/reference validation.
5. Add backup-age, failure, storage, checksum, and restore-test monitoring.
6. Rehearse deployment rollback and worker resumption without duplicate side effects.

## Recovery objectives

No approved targets exist. Proposed targets requiring approval: critical account/application data RPO ≤24 hours and RTO ≤8 hours; resume files and interview records should be reviewed separately because key/file recovery is required. These are planning proposals, not measured commitments.
