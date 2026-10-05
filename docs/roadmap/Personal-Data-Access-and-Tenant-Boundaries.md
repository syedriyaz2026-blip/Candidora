# Personal Data Access and Tenant Boundaries

Candidate-owned endpoints use authenticated ownership queries; resume downloads independently check ownership. Agency application/job/interview paths derive scope from the job's agency and active membership. Admin routes use server-side admin guards. Account export derives the subject from the authenticated session and does not accept a user ID.

Synthetic tests cover private endpoint authentication, cross-user resumes/resources, cross-agency marketplace boundaries, and export secret omission. Full foreign interview/report/task/export matrix, post-revocation background work, and MySQL concurrency remain unverified.
