# Prompt 171 — Pagination and Sorting Verification

All inspected list endpoints use offset pagination with FastAPI bounds (`page >= 1`, page size capped at 100 for job lists). Counts are computed from the filtered SQL statement before offset/limit. Tenant and publication predicates are applied before pagination.

The candidate endpoint merges candidate-owned and public agency rows in Python and fetches up to `page * page_size` from each source. This preserves ordinary local behavior but has increasing work and offset consistency sensitivity under concurrent inserts. It is not a single globally ordered SQL page.

This prompt adds deterministic ID tie-breakers to candidate, public, and agency job ordering. Candidate merged rows are sorted by timestamp and job ID. Equal timestamps therefore have a stable order for an unchanged dataset. Concurrent inserts or updates can still move offset pages, as expected for offset pagination.

No response format was changed. Cursor pagination was not introduced because no requirement or existing contract justified that change.
