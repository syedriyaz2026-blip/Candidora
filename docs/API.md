# API

Interactive OpenAPI is at `/docs`, JSON at `/openapi.json`. Generate the checked artifact with `python -m backend.export_schema`.

Authentication returns `{user, csrf}` and sets an HTTP-only SameSite=Strict cookie scoped to `/api`. Send `X-CSRF-Token` on every authenticated mutation. `/api/auth/me` restores the current user and CSRF token after a page reload. Use `credentials: include` in browser requests. Invalid origins are rejected for mutations.

| API group | Operations |
| --- | --- |
| `/api/auth` | register, login, logout, me, active sessions and revoke |
| `/api/profile` | GET/PUT structured profile |
| `/api/resumes` | list, multipart upload, metadata/extraction corrections, download, delete |
| `/api/roles` | create, list, get, update, delete, duplicate, queue run |
| `/api/sources` | configure, test public discovery capability, delete |
| `/api/connections` | encrypted SMTP credentials, Gmail/Outlook OAuth start/callback, provider availability, authentication tests, disconnect |
| `/api/jobs` | paginated filtered listing, import, details, public role-mailbox suggestions, ignore toggle |
| `/api/public/jobs` | canonical SEO-safe public job listing and detail projection (including slug-plus-ID links) |
| `/api/public/marketing-leads` | consent-required, rate-limited website lead capture with bounded, non-sensitive fields |
| `/api/admin/leads` | permissioned CRM lead listing, summary, status/assignment/follow-up updates, and append-only activities |
| `/api/matching` | get/save seven weights totaling 100 |
| `/api/matches/{role_id}/recalculate` | recalculate existing jobs |
| `/api/applications` | shortlist, prepare, evidence-backed status updates and history |
| `/api/answer-bank`, `/api/contacts`, `/api/email-templates` | owned create/read/update/delete |
| `/api/emails` | draft, edit, explicit send/schedule authorization, cancel |
| `/api/scheduler` | per-role daily schedule and timezone |
| `/api/automation` | run history, detail, retry, cancel |
| `/api/dashboard`, `/api/daily-summary`, `/api/companies`, `/api/notifications` | reporting and daily summary notifications |
| `/api/health`, `/api/system-health`, `/api/admin` | liveness, authenticated dependency checks, admin records |
| `/api/account/export`, `/api/account` | export, password-confirmed deletion |
| `/api/universal` | authenticated universal industries, subjects, roles, role resolution, and super-admin coverage/seed controls |
| `/api/assessments` | question-bank administration, coverage, generation-job queue, candidate-session review, and question-type/experience catalogue endpoints |
| `/api/service-catalog` | public service marketplace list/detail, categories, cross-module relationship graph, entitlement listing, guarded activation, and admin coverage |

Errors use `detail`, either a safe string or validation items containing `loc`, `msg`, `type`. Validation does not echo inputs (passwords included). Ownership misses return 404. Auth failures return 401, CSRF/RBAC failures 403, conflicts 409, invalid business inputs 422 and quotas 429.

An HTTP 202 run/send response means durably queued, not successfully completed. Poll run/email status. A prepared application is not an application receipt. Email SENT confirms provider acceptance only, not delivery or reading.

OAuth callbacks use a short-lived SameSite=Lax browser nonce plus single-use state, PKCE and the original active session. This permits the provider redirect without weakening the normal session cookie. See EmailOAuth.md for provider setup.
