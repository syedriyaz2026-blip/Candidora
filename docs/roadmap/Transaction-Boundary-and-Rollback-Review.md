# Transaction Boundary and Rollback Review

`get_db()` creates one SQLAlchemy `SessionLocal` session per request and closes it with a context manager. SQLite enables foreign keys and a busy timeout; MySQL uses `READ COMMITTED` and pooled connections. API write handlers generally flush dependent rows and commit once at the endpoint boundary. Session close rolls back uncommitted work when an exception escapes.

The upload path compensates for a filesystem write when its database transaction fails. External email/provider/file effects are not part of the database transaction. There is no universal transaction wrapper, and handlers that commit before an external effect cannot provide atomicity.

No active database was reset or used for failure injection. Existing isolated API tests passed; production rollback and MySQL failure injection remain unverified.
