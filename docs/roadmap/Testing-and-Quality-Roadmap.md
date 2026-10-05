# Testing and Quality Roadmap

## Order by risk

1. P0: direct authorization/tenant matrix, MySQL concurrency/idempotency, migration/constraint safety, upload adversarial cases.
2. P1: candidate and agency Playwright workflows, worker/broker recovery, notification/provider fixtures, hosted CI.
3. P2: accessibility/responsive checks, API contract consistency, performance benchmarks.

## Completion criteria

Each P0/P1 item needs synthetic fixtures, isolated target verification, deterministic assertions, cleanup, and a recorded command/result. E2E requires candidate, agency, and admin flows. Worker tests require broker restart and lease/duplicate checks. Performance work requires measured baseline and target; no coverage percentage is required unless instrumentation is run.

Current evidence: full local pytest, 7 frontend tests, typecheck, build, Ruff lint passed; historical guarded MySQL evidence passed 85 tests. Ruff format has 16 findings. Hosted CI, E2E, live broker/provider, backup/restore, and performance baselines remain open.
