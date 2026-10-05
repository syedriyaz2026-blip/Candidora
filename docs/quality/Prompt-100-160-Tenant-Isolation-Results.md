# Prompt 100–160 Tenant Isolation Results

Candidate-owned routes use `owned()` filters; agency routes use server-side agency membership and job agency relationships; admin routes use `is_admin` guards. Synthetic tests verify cross-user and cross-agency denial for representative resources, resumes, jobs, applications, and notifications.

Remaining evidence gaps include every interview/report/task/export identifier, membership revocation during background processing, full recruiter/manager matrix, and MySQL concurrent access.
