# Database Query and Index Review

The active local path uses SQLAlchemy with SQLite; deployment configuration uses MySQL. Important query paths are in `backend/api/jobs.py`, `backend/api/agency.py`, `backend/api/operations.py`, `backend/api/resources.py`, `scheduler/service.py`, and `workers/runner.py`.

Observed source risks requiring measurement include dashboard aggregation, agency pipeline enrichment, repeated relationship lookups in list responses, and task/notification age scans. Existing routes apply result limits or pagination in many list paths. No execution plan or slow-query trace was captured in this sprint, so no index or migration change is justified.

The models already define indexes and uniqueness constraints for ownership, notifications, deliveries, tasks, and timestamps. Any future index must be supported by MySQL `EXPLAIN`, write-cost review, and an isolated migration test.
