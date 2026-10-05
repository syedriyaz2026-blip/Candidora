# Prompt 163 Test Oracle Audit

Strong oracles verify persisted state, response bodies, ownership denial, duplicate counts, encrypted/secret omission, and provider ambiguity. Weaker areas include status-only assertions in some endpoint probes, SQLite-only transaction behavior, incomplete concurrent negative cases, and mocked external integration outcomes.

The expected results for application uniqueness, interview idempotency, authorization, upload bounds, email ambiguity, and export secret filtering are independently justified by database constraints and documented behavior. No test was removed or weakened.
