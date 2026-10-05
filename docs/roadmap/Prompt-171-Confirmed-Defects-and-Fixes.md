# Prompt 171 — Confirmed Defects and Fixes

## Confirmed and fixed

Job list ordering did not include a deterministic secondary key. Equal timestamps could produce unstable offset pages across database executions. The smallest correction adds descending job ID tie-breakers to candidate, public, and agency job queries and to the candidate Python merge. Existing response shapes and ranking weights are unchanged.

## Confirmed limitation, not silently rewritten

Candidate discovery merges two independently paged datasets in Python and fetches up to `page * page_size` rows from each. This is bounded by the page-size contract but scales with the requested page and can shift under concurrent writes. A rewrite requires measured query plans and compatibility review, so it remains documented follow-up work.

No authorization bypass, SQL-structure injection, matching-weight defect, or stale frontend response defect was confirmed in the inspected code and existing synthetic tests.
