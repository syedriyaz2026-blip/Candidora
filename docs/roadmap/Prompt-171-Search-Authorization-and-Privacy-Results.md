# Prompt 171 — Search Authorization and Privacy Results

Synthetic authorization coverage confirms a candidate cannot retrieve another candidate's imported job, application, or matching record by identifier. Agency listings are scoped through the current agency membership, and public listings expose only approved published agency jobs. Candidate match queries are constrained by the authenticated user ID.

Counts are calculated from the same filtered statement as each list, so hidden rows are not included in list totals. The frontend is not the authorization boundary. Error handling returns generic not-found responses for foreign job/application identifiers in the inspected routes.

The candidate job merge has separate personal and public counts, which are intentionally kept separate by ownership/publication predicates. Cached search results are not introduced by the frontend hook; superseded requests are aborted and stale responses ignored. Resume content is not included in job-card match explanations. Full cross-role export/download review remains part of the broader privacy register.
