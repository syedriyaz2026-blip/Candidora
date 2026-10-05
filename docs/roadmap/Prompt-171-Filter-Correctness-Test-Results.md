# Prompt 171 — Filter Correctness Test Results

Implemented filters were traced to SQL predicates: escaped text across title/company/location, role and minimum stored match score, source membership, work mode JSON value, ignored flag, agency status, and public location. Combined filters use `AND` between filter groups and `OR` only among text fields.

Existing synthetic tests verify Hybrid filtering, SQL wildcard escaping, injection-shaped input, page lower bounds, empty later pages, ignored toggling, and foreign-record isolation. FastAPI validates numeric page, score, and page-size boundaries. Empty and whitespace text behave as no text filter because the current route only applies `q` when truthy; this is existing behavior.

No unsupported filters were added. Long-query limits, repeated query parameter policy, Unicode corpus coverage, and every dialect-specific JSON behavior remain unverified. The endpoint uses SQLAlchemy bind parameters; user input does not become SQL structure.
