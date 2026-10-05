# Role and Permission Matrix

| Role | View | Create/update | Delete/export | Approve/moderate | Privileged actions |
|---|---|---|---|---|---|
| Candidate/User | Own profile, resumes, roles, jobs, applications, interviews, notifications | Own profile, resumes, roles, applications, interview progress | Own resume/account/export where exposed | No agency/platform approval | No |
| Agency Owner | Approved agency members, jobs, pipelines, interviews | Agency settings, members, jobs, workflows, stages | Agency-scoped records where endpoint permits | Agency workflow and candidate decisions | No platform-wide access |
| Agency Manager | Agency-scoped recruiting data | Assigned agency operations | Endpoint and membership policy dependent | Recruiting decisions where permitted | No platform-wide access |
| Agency Recruiter | Assigned agency recruiting data | Assigned jobs/pipeline actions | Endpoint and membership policy dependent | Limited recruiting actions | No platform-wide access |
| Super Admin | Platform users/agencies/marketplace/admin data | Admin workflow decisions and protected role operations | Only explicit admin endpoints | Agency and marketplace moderation | Platform-wide admin guards |

Backend enforcement is authoritative: `current_user`, `owned`, `agency_user`, `verified_agency_user`, and `admin_user` in `backend/security.py` and agency route checks. Resource IDs are rechecked against user or agency ownership. Multiple active memberships use deterministic creation order plus ID tie-break. The complete adversarial matrix and membership-removal scenarios remain partial and require further verification.
