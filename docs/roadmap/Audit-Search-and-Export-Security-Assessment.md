# Audit Search and Export Security Assessment

The current admin endpoint exposes a bounded, newest-first audit list as part of `/api/admin`. It does not provide audit-specific search, date filtering, target filtering, pagination controls, or export. The endpoint is server-side admin protected; frontend filtering is not relied on for authorization.

Account export exists for the authenticated account and records an `account.exported` audit event, but there is no dedicated audit export. No export file, download token, or spreadsheet output was created or tested.
