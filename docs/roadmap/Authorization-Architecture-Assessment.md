# Authorization Architecture Assessment

Trusted identity comes from `backend.security.current_user`, which validates signed issuer/audience/expiry claims and a live, active, non-revoked session. Mutation requests also require the session CSRF value. `candidate_user`, `agency_user`, `verified_agency_user`, `super_admin_user`, `admin_user`, `agency_membership`, and `owned` provide backend enforcement.

Candidate-owned queries use user ownership. Agency routes select active membership and scope jobs/applications/interviews to the selected agency, with additional membership checks for sensitive actions. Admin routes use explicit admin dependencies. `public()` filters secrets, ownership identifiers, and storage keys from ordinary responses.

This sprint fixed a consistency gap: `current_agency` now orders memberships by `created_at, id`, matching `agency_membership` and preventing ambiguous selection when timestamps tie. Full endpoint/resource and membership-revocation coverage remains incomplete.
