# UI/UX Regression Test Results

**Date:** 2026-10-04

## Executed checks

| Check | Result |
|---|---|
| `npm test -- --run` | PASS — 7 tests |
| `npm run typecheck` | PASS |
| `npm run build` | PASS — Vite transformed 2,189 modules |
| `pytest tests\test_marketplace.py -q` | PASS — 3 tests, existing Starlette/httpx warning |
| `pytest tests\test_api.py tests\test_marketplace.py tests\test_workflows.py -q` | PASS — related API/role/workflow regression set, existing warning |
| Public login shell at 375×812 | PASS — screenshot captured at `.runtime/ui-audit-375x812.png` |
| Public login shell at 390×844 | PASS — screenshot captured at `.runtime/ui-audit-390x844.png` |
| Public login shell at 768×1024 | PASS — screenshot captured at `.runtime/ui-audit-768x1024.png` |
| Public login shell at 1366×768 | PASS — screenshot captured at `.runtime/ui-audit-1366x768.png` |
| Public login shell at 1920×1080 | PASS — screenshot captured at `.runtime/ui-audit-1920x1080.png` |

## Not executed

- Full authenticated Playwright workflows were not run. The existing demo dashboard test reads `.runtime/demo-login.txt`, which was removed during prior workspace cleanup; restoring it or creating a dedicated isolated browser fixture requires a deliberate fixture choice.
- Full authenticated visual screenshots, screen-reader review, and manual keyboard traversal were not completed. The captured public-shell screenshots were visually inspected at mobile and desktop sizes.
- No live provider, email, application submission, or production operation was used.

## Regression conclusion

The changed frontend compiles and its existing unit tests pass. Public-shell viewport checks completed without changing application data. Full workflow and visual acceptance remains limited by the missing authenticated E2E fixture and unavailable manual/browser review evidence.
