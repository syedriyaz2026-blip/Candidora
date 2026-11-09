# Security Event Logging Assessment

Request middleware emits structured JSON containing request ID, method, path, status, and duration. Unexpected failures log only path and exception type. Validation responses omit raw input values. These controls avoid passwords, tokens, resume contents, and request bodies in the inspected logs.

The global HTTP exception handler now persists API 401/403 responses, and the rate-limit handler persists HTTP 429 denials, as typed `SecurityEvent` rows with request ID, path, user-agent, and source IP metadata; focused tests verify forbidden and rate-limit correlation plus chain compatibility. Trusted-proxy identity, production alert routing, and cross-tenant 404 events remain unverified. This is an investigation-readiness control, not a reproduced exploit.
