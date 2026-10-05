# Prompt 170 Organization Permission Matrix

| Action | OWNER | MANAGER | RECRUITER | Platform admin |
|---|---|---|---|---|
| View/edit agency profile | View/edit; edit route allows OWNER/MANAGER | Edit | View via agency context | Admin workflows separate |
| List/add members | View/add; add allows OWNER/MANAGER | View/add | View only | User role path |
| Create agency job | Allowed by current route | Allowed | Allowed | Marketplace moderation |
| Publish/moderate job | Agency membership plus workflow rules | Same route rules | Same route rules where allowed | Admin decision routes |
| Review applications/interviews | Active agency membership | Active membership | Active membership | Admin scope as exposed |
| Invite/accept/transfer/revoke | No dedicated feature found | No dedicated feature found | No dedicated feature found | No dedicated feature found |

The matrix describes actual route guards, not an assumed role hierarchy. Full browser and concurrency verification remains open.
