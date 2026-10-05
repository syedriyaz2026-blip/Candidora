# Prompt 171 — Text Search Safety and Correctness

Search uses SQLAlchemy `ILIKE` with an explicit escape character. Percent and underscore are escaped before wildcard wrapping, so user wildcard characters are treated as literal text. Search spans title, company, and location for candidate discovery; public/agency queries also include description where implemented.

The implementation supports partial and case-insensitive matching through the database dialect. It does not provide semantic, embedding, or LLM search. No full-text index is configured. Very long input and database-specific collation/performance behavior require additional bounded measurement; no uncontrolled load test was run.

Regression evidence includes `"' OR 1=1 --"` and `%` returning no unintended records. Authorization is applied by the surrounding owner/public predicates, not by the search string.
