# Prompt 169 — Repeatability and Concurrency

The scanner uses an ordinary application database session. It does not acquire a global snapshot or lock, so concurrent commits can produce a mixed-time report. Repeated reports may differ when workers, uploads, or user actions are active.

Entity queries use bounded iteration and stable identifiers where findings are emitted. The current script has no database-specific statement timeout, snapshot option, or distributed coordination. Operators should run it against an isolated or quiet target with read-only credentials and record the target label, time, application revision, and database isolation settings.

The report is therefore repeatable only for an unchanged target under equivalent configuration. It is suitable for detection and triage, not for proving that production is globally consistent or for coordinating concurrent repair.
