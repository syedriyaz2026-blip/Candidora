# Feature Acceptance Matrix

| Feature | Roles/routes and backend | Status/evidence | Limitation / next action |
|---|---|---|---|
| Registration, login, sessions, profile | Public auth; `/api/profile`, `/api/auth/*` | Implemented and verified by API tests | Recovery/MFA/SSO unavailable |
| Resume upload, parsing, versions, download/delete | Workspace; `/api/resumes*` | Implemented and tested with encrypted storage and ownership | Malware/OCR adversarial coverage incomplete |
| Discovery and matching | Jobs/Roles; `/api/jobs*`, `/api/matches*`, `/api/matching` | Implemented; dedupe and matching tests pass | External source reliability partial |
| Applications and lifecycle | Candidate `/api/applications*`; agency application routes | Implemented and workflow-tested | MySQL concurrency evidence incomplete |
| Interviews and reports | Candidate/agency interview routes | Implemented; workflow and review tests pass | Browser E2E and live scheduling unverified |
| Notifications and outreach | `/api/notifications*`, `/api/emails*` | In-app and fixture behavior tested | SMTP/OAuth delivery unverified |
| Agency onboarding/membership/jobs | `/api/agency/*` | Implemented; marketplace tests pass | Full role matrix partial |
| Super Admin moderation | `/api/admin/*` | Protected routes and workflows tested | Production admin operations unverified |
| API/database/migrations | FastAPI, SQLAlchemy, MySQL/SQLite, Alembic | Local and historical isolated migration evidence | Hosted/staging run unavailable |
| Workers/scheduler | DB polling active locally; Celery optional | Lease/retry/scheduler tests pass | Redis/Celery runtime unavailable |
| Security/privacy | Sessions, CSRF, hashing, encryption, ownership, audit | Implemented and tested in local scope | Retention, backup, MFA, malware controls incomplete |
| UI/UX | React pages, responsive shell, accessibility foundation | Build/tests and visual spot checks pass | Full browser/accessibility audit pending |
| Deployment/operations | Compose, startup scripts, health/readiness, runbooks | Configuration/source verified | No production deployment, monitoring, backup drill |
