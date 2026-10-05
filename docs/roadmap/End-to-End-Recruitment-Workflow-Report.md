# End-to-End Recruitment Workflow Report

**Date:** 2026-10-04  
**Scope:** synthetic API/integration validation; browser E2E not executed

## Results

| Workflow | Result | Evidence |
|---|---|---|
| Candidate registration, session, profile | PASS within API scope | `tests/test_api.py`, `tests/test_extended_api.py` |
| Resume upload, parse, download/delete, ownership | PASS within API scope | `tests/test_api.py`, `tests/test_extended_api.py` |
| Job discovery, filtering, matching, dedupe | PASS within API scope | `tests/test_api.py`, `tests/test_extended_api.py` |
| Application creation/submission and duplicate behavior | PASS within API scope | `tests/test_api.py`, `tests/test_extended_api.py` |
| Agency job moderation and candidate review | PASS within API scope | `tests/test_marketplace.py` |
| Interview rounds, completion, review, offer | PASS within API scope | `tests/test_marketplace.py`, `tests/test_workflows.py` |
| Direct role boundaries | PASS for tested combinations | `tests/test_marketplace.py`, `tests/test_api.py` |
| Browser candidate/agency/admin journey | NOT RUN | Requires running seeded stack/browser session; no claim made |

The API scenarios use synthetic records and test fixtures. The attempted parallel pytest invocation produced SQLite fixture-teardown races (`no such table`); it was invalidated and the affected suites were rerun sequentially successfully. This exposes a test-isolation limitation for parallel local execution, not a workflow defect.

OCR, malware scanning, proctoring, camera recording, semantic-provider matching, live email, Redis/Celery delivery, and production behavior were not claimed.
