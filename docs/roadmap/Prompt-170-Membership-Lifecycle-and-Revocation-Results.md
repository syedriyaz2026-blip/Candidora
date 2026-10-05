# Prompt 170 Membership Lifecycle and Revocation Results

Membership authorization checks `active=True` on protected agency operations, and admin role changes can deactivate memberships for a target user. Existing sessions still undergo current membership checks on agency routes. Synthetic marketplace/API tests cover active membership boundaries and deterministic multi-agency selection.

Dedicated member role-change, suspend/reactivate, invitation acceptance, ownership transfer, and in-flight worker revocation tests are not available. Historical jobs/applications are not deleted as a side effect of membership checks.
