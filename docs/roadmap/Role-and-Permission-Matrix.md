# Role and Permission Matrix

| Role/model | Candidate data | Agency/jobs | Applications/interviews | Platform administration |
|---|---|---|---|---|
| Candidate (`account_type=candidate`) | Allowed for own records | Public approved jobs; denied agency management | Own application/interview actions subject to state | Denied |
| Agency Owner (`AgencyMember.role=OWNER`) | Candidate data only through authorized agency application context | Conditional: own active agency; profile/members/jobs/workflows | Conditional: own agency applications/interviews | Denied |
| Agency Manager (`MANAGER`) | Conditional: authorized agency recruitment context | Conditional: own agency profile/members/jobs per route | Conditional: own agency pipeline/interviews | Denied |
| Recruiter (`RECRUITER`) | Conditional: authorized agency recruitment context | Conditional: own agency jobs/pipeline | Conditional: permitted stage/decision/interview routes | Denied |
| Platform admin (`User.is_admin=true`) | Platform admin routes as implemented | Platform-wide moderation/user/workflow routes | Platform administration as implemented | Allowed through `super_admin_user`/`admin_user` |

The implementation has `candidate` and `agency` account types, membership roles, and a single `is_admin` flag. Admin and Super Admin are not separate persisted roles. Ownership, active membership, approved agency state, and workflow state are conditional requirements. Public published marketplace jobs are intentionally cross-agency visible.
