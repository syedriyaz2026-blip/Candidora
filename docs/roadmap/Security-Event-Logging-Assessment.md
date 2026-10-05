# Security Event Logging Assessment

Request middleware emits structured JSON containing request ID, method, path, status, and duration. Unexpected failures log only path and exception type. Validation responses omit raw input values. These controls avoid passwords, tokens, resume contents, and request bodies in the inspected logs.

Authentication failures, repeated authorization denials, suspicious rate activity, and cross-tenant 404/403 attempts are not consistently persisted as typed security events. Request IDs are generated and returned as `X-Request-ID`, but are not stored in audit rows. This is an investigation-readiness gap, not a reproduced exploit.
