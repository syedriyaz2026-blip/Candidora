# Frontend-Backend Contract Audit

`frontend/src/api.ts` is the shared integration boundary. It calls relative `/api` paths, sends cookies, adds CSRF for mutations, preserves FormData content types, parses JSON, dispatches a session-expired event on 401, and formats backend `detail` errors. This matches `backend/main.py` and the auth routes.

Reviewed consumers use backend route groups for jobs, applications, interviews, agency actions, notifications, outreach, operations, and resume downloads. The frontend uses the documented pagination shape for jobs and status strings returned by the application workflow. No confirmed live contract mismatch was found in this review.

Remaining risks are broad `Row`/`any` frontend types, endpoint-specific ungenerated response types, browser E2E not executed, and optional provider responses not verified. These are governance gaps; no runtime contract rename was made.
