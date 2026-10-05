# Audit Pipeline Reliability and Monitoring

Database audit writes use the request transaction. Background tasks use independent sessions, but worker actions are primarily represented by task/run state and logs rather than normalized audit rows. Middleware logging is local application logging; centralized retention, alerting, audit backlog monitoring, and log-destination failure detection are not configured.

If audit persistence fails, ordinary database transaction behavior rolls back the pending operation when the exception escapes. No dedicated audit outage policy distinguishes critical administrative actions from ordinary events.
