# Prompt 169 — Operator Runbook

1. Select an approved isolated or local target and a read-only database credential. Do not use an unrestricted production credential.
2. Confirm the storage root and application revision. Avoid sharing the JSON report outside the approved workspace.
3. Set the three environment confirmations shown in the design document and run the script from `D:\JOB_AGENT`.
4. Save the JSON output with target label and timestamp. Review counts and bounded findings by tenant and record ownership.
5. Classify each finding using the rule register. Do not delete files, rows, memberships, tasks, or audit data from the report.
6. If repair is needed, create an approval record with before/after evidence, rollback, and audit requirements. Execute only through a separate approved maintenance procedure.
7. Rerun the diagnostic after recovery and compare reports. Differences caused by concurrent activity must be explained.

If the guard refuses to run, stop and correct the environment rather than bypassing it. If a database permission or timeout error occurs, preserve the error and have the environment owner configure the approved read-only execution context.
