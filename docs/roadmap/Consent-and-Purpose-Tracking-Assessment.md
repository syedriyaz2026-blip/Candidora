# Consent and Purpose Tracking Assessment

The repository implements operational preferences for notification email/high-match behavior, contact consent for outreach, and explicit interview device consent. Interview starts now also record the consent and readiness decision in the immutable interview event stream; current session evidence remains available for workflow reads.

The schema now includes an append-only, owner-scoped consent ledger exposed through `/api/privacy/consents` and `/api/privacy/consents/revoke`. Each event records purpose, version, action, source, and timestamp. Legal owners still need to define the authoritative purpose catalog, retention periods, and jurisdiction-specific wording before enabling automated policy decisions. Communication preferences must not be treated as comprehensive legal consent evidence.
