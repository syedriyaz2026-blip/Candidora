# UI/UX Design System

The frontend is React/TypeScript under `frontend/src`. `App.tsx` provides the shell, routes, authentication state, skip link, and main landmark. Feature pages are in `pages/` for Workspace, Jobs, Roles, Dashboard, Agency, Operations, and Outreach. Shared API behavior is in `api.ts` and shared presentation helpers in `ui.tsx`.

Global styles are in `styles.css` and `readability.css`. They define light/dark theme tokens, semantic blue/focus colors, spacing, cards, tables, forms, dialogs, responsive layouts, and reduced-motion behavior. The shell supports responsive widths, loading/error/empty states, keyboard skip navigation, and accessible main content focus. Existing visual audits found the foundation improved but full authenticated browser/accessibility regression remains open.

Reuse existing tokens and shared components before adding page-specific styles. Validate focus, labels, contrast, responsive layouts, error states, and permission-denied states when changing UI.
