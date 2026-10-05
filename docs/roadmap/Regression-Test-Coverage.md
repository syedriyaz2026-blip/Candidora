# Regression Test Coverage

## Strong direct coverage

- Authentication, CSRF, logout, password/session protections, validation redaction.
- Candidate ownership, tenant isolation, resume upload validation and encrypted storage.
- Job import deduplication, matching, agency publication/moderation, and API validation.
- Application transitions, duplicate prevention, interviews, review gates, offers, and audit behavior.
- Notification deduplication, pagination, worker retry/dead-letter behavior, lease recovery, and scheduler dispatch.
- Agency membership and deterministic multi-agency context selection.

## Partial coverage

- Full role matrix across every protected endpoint and membership-removal effects.
- MySQL concurrency and transaction behavior beyond the historical guarded integration run.
- Browser workflows for candidate, agency, and Super Admin roles.
- External provider timeout/rate-limit behavior and live notification delivery.
- Upload malware/OCR capabilities, backup restore, and production deployment rollback.

No coverage percentage is reported because coverage instrumentation was not executed.
