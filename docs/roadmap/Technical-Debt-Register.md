# Technical Debt Register

| ID | Debt and evidence | Impact | Remediation / risk | Decision |
|---|---|---|---|---|
| TD-001 | 16 files fail strict Ruff format; CI-CD report | CI noise and merge friction | Format only identified files, rerun tests; low regression risk | Do in M1 |
| TD-002 | Large route modules (`backend/api/agency.py`, `operations.py`) | Harder review and ownership reasoning | Extract only after coverage; medium regression risk | Defer until gates pass |
| TD-003 | Mixed local polling and optional Celery paths | Operational behavior differs by environment | Document and test both before choosing consolidation | Do in M4 |
| TD-004 | API error responses vary by route | Client handling and diagnostics inconsistent | Inventory and standardize incrementally with contract tests | P2 |
| TD-005 | Browser E2E depends on seeded services | Release regressions can escape local unit tests | Make CI setup deterministic; do not add duplicate framework | P1 |
| TD-006 | Historical requirements Prompt 01–124 lack authority | Scope and acceptance uncertainty | Obtain product-owner decisions; preserve unknowns | Blocked/clarification |
| TD-007 | Local file logs without central aggregation | Incident evidence may be fragmented | Add approved sanitized collector in staging | P1 |

No broad refactor or framework upgrade is justified by current evidence. Query/index changes require measured slow-query evidence first.
