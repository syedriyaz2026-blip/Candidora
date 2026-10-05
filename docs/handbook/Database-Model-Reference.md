# Database Model Reference

SQLAlchemy models are in `backend/models.py`; migrations are in `database/migrations/versions/` with current Alembic head `i12345678901`. Local development supports SQLite; the deployment configuration uses MySQL. Schema changes must be made through Alembic and verified against an isolated `_test` database.

Core entities include `User`, `Session`, `Agency`, `AgencyMember`, `Profile`, `Resume`, `ResumeVersion`, `ResumeParseAttempt`, `Role`, `Source`, `Company`, `Job`, `JobSource`, `Match`, `Application`, `ApplicationEvent`, `ApplicationDecision`, `Offer`, `InterviewRound`, `InterviewSession`, `InterviewEvent`, `InterviewReport`, `InterviewReview`, `Notification`, `NotificationDelivery`, `EmailMessage`, `Task`, `Run`, `Schedule`, `Audit`, `WorkflowDefinition`, `WorkflowExecution`, `Quota`, and `Heartbeat`.

Ownership is represented by user IDs on candidate-owned records; agency records link to `Agency` and `AgencyMember`. Applications link candidates to jobs, interviews and offers link to applications, and tasks/runs support background processing. Foreign keys, uniqueness, timestamps, lease fields, and notification delivery constraints are defined in the model and migrations. Never run schema-reset fixtures against the real application database.
