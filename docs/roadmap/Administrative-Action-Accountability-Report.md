# Administrative Action Accountability Report

Administrative and agency moderation endpoints use server-side `admin_user`, `super_admin_user`, or membership dependencies. Role changes, agency decisions, marketplace decisions, workflow changes, and important agency actions call `audit()` before commit. Ordinary users have no audit write or delete endpoint.

Audit detail stores action-specific identifiers and notes, but success/failure outcomes are not represented by a formal outcome field. Failed dependency checks and failed transactions therefore have incomplete durable accountability. No impersonation feature exists, and client-supplied actor IDs are not used by the audit helper.
