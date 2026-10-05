# Membership Revocation and Permission Lifecycle

Membership records contain `active` and role values. Authorization queries read active membership from the database on each request; permissions are not stored as long-lived client claims. The deterministic selection uses `created_at, id`.

Membership creation is owner/manager guarded through agency routes. The repository has limited direct membership-removal and role-reduction workflow coverage. A required follow-up is a synthetic test that authorizes a member, deactivates/reduces membership, then verifies all new agency resource requests are denied. Concurrent revocation versus an in-flight mutation needs isolated MySQL validation.
