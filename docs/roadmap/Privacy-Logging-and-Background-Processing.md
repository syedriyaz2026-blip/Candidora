# Privacy Logging and Background Processing

Request logs record request ID, method, route, status, and duration. Unexpected errors record route and exception type. Validation responses omit raw values. Worker run logs contain operational source names/messages and task state; no full resume payload is placed in the task target, which is an identifier.

External provider requests can contain the intended message or job data by design, but live provider processing was not exercised. Centralized log retention, access policy, redaction scanning, and distributed queue payload controls remain unverified.
