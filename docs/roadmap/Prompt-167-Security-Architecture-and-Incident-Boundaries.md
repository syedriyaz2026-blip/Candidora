# Prompt 167 Security Architecture and Incident Boundaries

Authentication uses signed issuer/audience/expiry-checked cookies backed by server-side `Session` rows. `current_user` checks session ownership, revocation, expiry, and account active state on protected requests; CSRF and origin checks protect mutations. Authorization uses candidate/agency/admin dependencies, ownership queries, and active agency membership.

Audit rows are database records written through the shared helper. Request logs are local structured logs. Resume files are encrypted under generated keys. Authentication abuse uses database-backed attempts/quotas. Redis/Celery, centralized detection, immutable audit storage, live alerting, and production secret management are not verified.
