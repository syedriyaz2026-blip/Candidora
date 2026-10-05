# Prompt 171 — Search and Retrieval Architecture

Candidate discovery is served by `GET /api/jobs` in `backend/api/jobs.py`, rendered by `frontend/src/pages/Jobs.tsx`, and fetched through `useQuery` in `frontend/src/ui.tsx`. It combines the candidate's imported jobs with approved published agency jobs. Candidate-owned detail access is checked by owner; agency-public detail access requires `AGENCY`, `PUBLISHED`, and `APPROVED`.

Agency public listing is `GET /api/public/jobs`; agency management is `GET /api/agency/jobs`. Agency application/pipeline retrieval is in `backend/api/agency.py`; candidate applications and dashboard summaries are in `backend/api/jobs.py` and `backend/api/operations.py`.

Supported candidate filters are text (`title`, `company`, `location`), role match, source, minimum score, work mode, and ignored state. Pagination is offset based with `page >= 1` and `1 <= page_size <= 100`. Text is escaped before `ILIKE`. Matching is stored in `Match` and computed by `backend/matching.py` during import/recalculation. No semantic search provider or dedicated search index is configured.

The frontend debounces job text input by 280ms, synchronizes filters in the URL, and `useQuery` cancels superseded requests and ignores stale responses. Agency and public listing endpoints use SQL counts and bounded offset/limit queries. The candidate endpoint currently performs a Python merge of two independently queried collections; this is a measured design limitation for larger datasets.
