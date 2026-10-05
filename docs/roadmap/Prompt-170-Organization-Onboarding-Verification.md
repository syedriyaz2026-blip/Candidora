# Prompt 170 Organization Onboarding Verification

Agency accounts are created through registration/admin role flows with an `Agency` row and initial `OWNER` membership in supported paths. Agency profile validation uses bounded fields and URL/email schemas. Agency owner uniqueness and membership uniqueness are database constraints.

No separate invitation-based onboarding, approval automation, ownership transfer, or organization deactivation flow was found. Registration/approval and live navigation were not browser-tested; no new onboarding behavior was added.
