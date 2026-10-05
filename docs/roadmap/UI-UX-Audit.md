# UI/UX Audit

**Date:** 2026-10-04  
**Scope:** Existing React/TypeScript application before the modern UI pass.

## Existing product surface

The application uses React 19, React Router, TypeScript, `lucide-react`, Recharts, and a hand-built CSS system. It has one authenticated shell with role-aware navigation and lazy-loaded routes.

| Surface | Routes/pages | Current evidence | Priority |
|---|---|---|---:|
| Authentication | `/`, `/login` | Login/register are API-backed, have validation, error feedback, password autocomplete, and encrypted-data trust copy | P1 |
| Candidate overview | `/dashboard` | Dashboard, recommendation/application/interview/notification panels and empty/loading states | P1 |
| Discovery and applications | `/jobs`, `/jobs/:id`, `/applications`, `/applications/:id` | Search/filter/import/shortlist, job details, preparation, evidence-backed status, interview/offer views | P0 |
| Candidate toolkit | `/roles`, `/roles/:id`, `/resumes`, `/profile`, `/sources`, `/connections`, `/contacts`, `/emails`, `/email-templates`, `/answer-bank` | Real API-backed forms and reusable panels/fields | P1 |
| Automation | `/automation`, `/scheduler`, `/notifications`, `/companies`, `/settings`, `/system-health` | Operational lists, schedules, notifications, settings and health views | P1 |
| Agency | `/agency` | Profile, verification state, jobs, applicant review, workflow stages, interviews and offers | P0 |
| Super Admin | `/admin` | Admin moderation/workflow views and role-gated access | P0 |

## Reusable system already present

- `App.tsx` provides the authenticated shell, role gate, sidebar, topbar, mobile drawer, command palette, theme switcher, session expiration handling, and toast feedback.
- `ui.tsx` provides `Button`, `PageHeader`, `Panel`, `Badge`, `Score`, `Empty`, `LoadState`, `Modal`, `Field`, and query/action hooks.
- `styles.css` provides the main light/dark tokens, shell layout, controls, panels, tables, forms, overlays, dashboard, pipeline, and responsive rules.
- `readability.css` contains later readability overrides, including dark-theme contrast and mobile adjustments.
- Existing tests cover shared UI rendering; Playwright suites exist but were not executed in this audit.

## Findings

1. The visual language is already coherent: warm neutral surfaces, a restrained green accent, Lucide icons, semantic badges, shared panels, and a responsive shell. A full framework replacement would add risk without improving the existing architecture.
2. The CSS file is large and contains later, narrowly scoped overrides and fallback tokens such as `--ink`, `--panel`, and `--surface`; these should be consolidated gradually rather than rewritten wholesale.
3. The shell has keyboard-accessible navigation, focus-visible rules, a mobile menu, theme switching, and a command palette. A skip link and explicit main-content target are missing from the shell.
4. Shared status tokens are incomplete. Success, warning, danger, and neutral states exist through component classes, but info/focus/motion semantics are scattered across the stylesheet.
5. Several pages use dense tables and multi-control review cells. They are functionally rich but need responsive overflow, concise status hierarchy, and careful visual review at mobile widths.
6. Loading, error, empty, retry, and toast primitives already exist and should be reused rather than recreated per page.
7. The route shell correctly gates candidate, agency, and Super Admin paths at the frontend, but API authorization remains the security boundary.

## Prioritized implementation plan

| Priority | Change | Acceptance |
|---:|---|---|
| P0 | Add skip navigation and stable main landmark | Keyboard users can jump directly to route content; focus is visible |
| P0 | Consolidate semantic tokens for focus, info, warning, danger, and motion | Light/dark themes use shared variables; reduced-motion preference is respected |
| P1 | Improve shell spacing and responsive content padding without changing route behavior | Desktop, tablet, and mobile retain usable navigation and readable content |
| P1 | Improve shared controls and status presentation using existing components | Buttons, badges, fields, panels, tables, and empty/error states have consistent states |
| P2 | Review dense candidate/agency tables and pipeline at browser widths | No horizontal clipping beyond intentional table scrolling; actions remain discoverable |
| P2 | Run frontend tests, typecheck, production build, and browser checks | Actual results are recorded; unavailable browser checks remain explicitly unverified |

