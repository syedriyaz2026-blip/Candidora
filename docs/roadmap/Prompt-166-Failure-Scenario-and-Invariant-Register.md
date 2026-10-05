# Prompt 166 Failure Scenario and Invariant Register

| Scenario | Required invariant | Current evidence |
|---|---|---|
| DB failure before commit | No partial business state | Session rollback conventions/tests; MySQL injection unverified |
| Duplicate application request | One logical application | Unique constraint and API tests |
| Worker duplicate delivery | One claimed task at a time | Conditional task claim tests |
| SMTP timeout after DATA | No false SENT or blind resend | `ACTION_REQUIRED` email tests |
| Parser failure | No successful fabricated result | Parser/API tests |
| Unauthorized retry/access | No state or side effect change | Ownership/role tests |
| Account/file deletion failure | Cleanup failure observable/retryable | Known open gap; no reconciliation |
| Client retry after ambiguous response | Contract-specific idempotency | Mixed; email protected, some writes state-guarded |
