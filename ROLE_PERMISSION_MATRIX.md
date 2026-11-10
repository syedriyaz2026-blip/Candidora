# Role and permission matrix

| Role | Relationship read | Relationship create/revoke |
|---|---|---|
| Candidate | Own endpoint edges and explicitly exposed edges | Own candidate edges; consent still required for agency relationship types |
| Agency recruiter/admin | Edges for active agency membership | Edges within the agency/assigned company scope |
| Company/HR | Organization-owned edges | Organization-owned edges subject to existing role permissions |
| Platform admin | Platform scope | Platform scope, audited |

This table supplements the existing database-driven RBAC matrix. It is not a frontend-only authorization rule.
