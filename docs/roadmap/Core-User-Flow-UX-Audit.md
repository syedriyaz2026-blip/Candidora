# Core User Flow UX Audit

## Findings addressed

1. Candidate actions linked to `/roles/new` from the dashboard and role list, but the route was missing. The link now opens the existing `RoleEditor` in create mode.
2. Candidate and agency users could see a “System health” link that was restricted to administrators. The link now appears only for administrators, preventing a misleading redirect.
3. Mobile search and navigation friction was corrected: search remains available at narrow widths and the drawer closes after navigation.

## Core journey model

The candidate path is now coherent: dashboard → create role or discover jobs → review match → shortlist/application → application status and notifications. The agency path is agency workspace → manage job → review pipeline → interview/offer actions. Administrative monitoring is separated from candidate and agency navigation.

The backend remains the authority for permissions, ownership, publication state, and workflow transitions. Frontend redirects are role-aware and do not grant access.
