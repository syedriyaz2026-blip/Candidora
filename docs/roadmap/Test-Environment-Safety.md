# Test Environment Safety

- Backend fixtures use SQLite by default or an explicitly named `_test` MySQL database; the test configuration refuses a non-test MySQL database before schema reset.
- Migration and MySQL helper scripts derive a guarded isolated target and stop when the target is not safe.
- Tests use synthetic users, resumes, jobs, applications, and notification data.
- External providers and live email delivery are not invoked by the local suite.
- Browser E2E uses seeded test data and requires an explicitly started local stack.
- CI uses ephemeral service containers and CI-only credentials.
- No production data was reset, reseeded, dropped, truncated, or migrated during this audit.
