# API Error Handling Assessment

`backend/main.py` provides safe handling for validation errors, integrity conflicts, unexpected exceptions, request-size violations, and origin failures. Validation strips raw input values; unexpected responses use a generic message and logs contain only path and exception type. Responses carry `X-Request-ID`.

Route-level errors use FastAPI HTTP exceptions with status codes for auth, ownership, conflicts, invalid state, file validation, rate limits, and unavailable dependencies. The main governance gap is the absence of a universal machine-readable error code/retryability field; adding one would be a compatibility project and is deferred. No SQL, stack trace, secret, storage path, or resume content is intentionally returned to clients.
