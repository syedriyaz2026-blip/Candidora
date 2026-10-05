# Personal Data Export Security

`GET /api/account/export` derives the account from the authenticated user, serializes records owned by that user, filters sensitive columns through `public()`, and records `account.exported` in the audit table. Tests verify that password hashes and encrypted provider secrets are excluded and anonymous access is rejected.

The export is an inline JSON response. There is no export job, temporary archive, download token, expiry policy, concurrent-export limiter, or partial-file cleanup path. Export size and schema governance require future product/privacy decisions.
