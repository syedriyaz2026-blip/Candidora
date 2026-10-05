# Prompt 171 — Database Query and Index Analysis

Representative job list queries use SQL filters, counts, ordering, offset, and limit. Job models have indexes including `ix_jobs_user_created`, agency ID, match job/user/role indexes, and `ix_matches_user_role_score`. Match list retrieval orders by score, and list enrichment batches matches, sources, and applications for a page rather than querying each card independently.

The candidate merge remains the principal query-shape limitation: two filtered counts, two `page * page_size` fetches, and per-row enrichment calls are used. At larger pages this can increase work and memory. A single UNION/normalized projection or cursor design could improve this, but it would require contract and dialect measurements first.

No index was added solely by column frequency. No production query plan or live latency claim is made. SQLite test plans, MySQL plans, representative row counts, query counts, and write-overhead measurements remain unexecuted. Therefore no evidence-based schema migration is proposed by Prompt 171.
