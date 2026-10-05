# Prompt 171 — Performance Baseline and Results

No new production-scale performance claim is made. A bounded synthetic endpoint benchmark and database query-plan capture were not run because no isolated populated MySQL target was supplied. The existing implementation uses SQL filtering and bounded pages, but candidate discovery performs a Python merge and `page * page_size` source fetches.

The only code change is deterministic ordering by ID for equal timestamps. It changes tie behavior, not the intended ranking semantics. Before/after latency, query count, response size, and memory measurements are therefore **not available**. The next safe measurement should use the existing isolated test infrastructure with fixed synthetic jobs, candidates, agency records, and repeated requests.

Functional verification passed with the focused backend suite and frontend 7-test suite; those are correctness checks, not performance measurements.
