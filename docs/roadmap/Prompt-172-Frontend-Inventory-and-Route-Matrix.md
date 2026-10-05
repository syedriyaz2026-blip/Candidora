# Prompt 172 — Frontend Inventory and Route Matrix

The frontend is React 19 + TypeScript + Vite with React Router, custom CSS, and Vitest/Testing Library. Lazy-loaded pages are defined in `frontend/src/App.tsx`.

| Route group | Components | Roles | Main capabilities |
|---|---|---|---|
| `/dashboard`, `/jobs`, `/jobs/:id` | `Dashboard`, `Jobs`, `JobDetail` | Candidate | Discovery, filters, matching display, job detail |
| `/roles`, `/roles/:id` | `Roles`, `RoleEditor` | Candidate | Role preferences and matching configuration |
| `/applications`, `/applications/:id` | `Applications`, `ApplicationDetail` | Candidate | Shortlist, submit, status, interview workflow |
| `/profile`, `/resumes`, `/sources`, `/connections` | `Workspace` exports | Candidate | Profile, resume, source and connection management |
| `/contacts`, `/emails`, `/answer-bank` | `Outreach` exports | Candidate | Contacts, templates, answers, outreach |
| `/scheduler`, `/automation`, `/settings`, `/notifications` | `Operations` exports | Candidate/admin | Operations, settings, notifications |
| `/agency` | `AgencyDashboard` | Agency | Job management, applicant review, workflows |
| `/admin`, `/companies`, `/system-health` | `Operations` exports | Admin | Administration, companies, health and governance |
| unknown routes | Inline not-found view | Authenticated | Return to overview |

All authenticated content is inside the app shell with sidebar navigation, a topbar, skip link, main landmark, lazy-loading fallback, and toast status. Login/register is a separate responsive landmark. Actual route availability remains role-gated by `RoleGate` and backend authorization.
