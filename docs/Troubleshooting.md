# Troubleshooting

| Symptom | Check |
| --- | --- |
| UI cannot sign in | Use localhost:28778 consistently; verify API /api/health, .env origin, session secret and cookie settings. |
| Run stays QUEUED | Confirm a worker and scheduler process are running. Local mode uses workers.runner; Docker mode needs Redis and Celery. |
| Redis is unavailable | Expected in direct local mode. For production start Redis and the Celery/scheduler processes. |
| MySQL is unavailable | Start only the workspace MySQL instance on port 28779, or Docker after stopping local port conflicts. Inspect .runtime/mysql-local/server.log. |
| Connection test fails | Set SMTP_HOST, SMTP_PORT, SMTP_FROM and TLS, restart API, then save supported credentials and test again. No test mail is sent. |
| Application is MANUAL_REVIEW | Current adapters prepare applications but do not submit them. Open the original job, submit yourself, then record evidence. |
| Email is ACTION_REQUIRED | Sending may have been accepted before interruption. Inspect provider Sent mail; do not blindly retry. |
| Source returns 429 or 403 | Respect provider restrictions; lower configured frequency or use manual import. No bypass is provided. |
| No matches | Verify enabled role/source, selected board/resume, correct skills, threshold and exclusions. Inspect the run log and per-job explanation. |
| Resume fields are missing | Use readable PDF/DOCX/TXT. OCR is not implemented. Review/correct extracted skills and years. |
| Role keywords look empty after reopening | Fixed controlled initialization; reload current frontend build. |
| Docker command cannot reach engine | Start Docker Desktop separately when appropriate; current local services work without it. No other agent's service is modified. |
| Port conflict | The local launcher refuses occupied ports. Identify the owner and choose an isolated port/origin configuration; never kill unrelated processes. |

API, frontend, worker and scheduler logs are in `.runtime`. Logs contain IDs, states and error categories; never add passwords, tokens, full resumes or private email bodies to logs.
