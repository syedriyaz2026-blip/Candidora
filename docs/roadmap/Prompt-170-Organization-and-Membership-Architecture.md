# Prompt 170 Organization and Membership Architecture

The confirmed model is `User` plus `Agency` and `AgencyMember`. An agency has one unique `owner_user_id`; memberships link an agency and user with a unique pair, `role`, and `active` flag. Supported membership roles are `OWNER`, `MANAGER`, and `RECRUITER`. Platform administration is represented by `User.is_admin`; it is not a separate persisted role.

Jobs may reference `agency_id`; agency routes select an active membership deterministically by creation time and ID. Invitations, ownership transfer, organization deactivation, and separate suspension/reactivation workflows were not found.
