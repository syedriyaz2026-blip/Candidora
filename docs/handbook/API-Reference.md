# API Reference

All application routes are prefixed `/api`. Public routes include registration, login, `/health`, `/ready`, public marketplace jobs, and OAuth provider discovery. Authenticated candidate routes cover profile, resumes, roles, sources, jobs, matches, applications, interviews, notifications, settings, export, and account deletion. Agency routes begin `/agency/*`; platform admin routes begin `/admin/*`; outreach routes cover connections and email drafts.

Representative contracts are grounded in the route modules:

| Area | Methods and paths | Auth/ownership |
|---|---|---|
| Auth | `POST /register`, `POST /login`, `GET /me`, `POST /logout`, session routes | Public for entry; session/CSRF thereafter |
| Resources | `GET/PUT /profile`, `GET/POST/PATCH/DELETE /resumes`, `GET/POST/PUT/DELETE /roles` | Authenticated owner |
| Jobs | `GET /jobs`, `POST /jobs/import`, `GET /jobs/{id}`, `POST /jobs/{id}/ignore` | Authenticated owner/public only for published marketplace routes |
| Applications | `GET/POST /applications`, submit, detail, interview, offer decision | Candidate owner; agency routes enforce agency membership |
| Agency | profile, members, jobs, applications, pipeline, stages, workflows, interview review | Agency membership and approved-state checks |
| Admin | agency/marketplace review, user role, workflows, dashboard | `admin_user` only |
| Operations | scheduler, automation, notifications, dashboard, `/health`, `/ready`, `/system-health`, export/delete | Authenticated except liveness/readiness |

Validation failures return 422, unauthenticated requests 401, forbidden actions 403, missing owned resources generally 404, conflicts 409, and unavailable dependencies 503. Exact request fields and response schemas are defined in `backend/schemas.py` and route functions; do not infer undocumented endpoints.
