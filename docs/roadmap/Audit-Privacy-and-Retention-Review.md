# Audit Privacy and Retention Review

Audit rows primarily store internal user and target IDs plus action-specific metadata. The shared `public()` serializer hides `user_id`, credentials, encrypted secrets, CSRF values, and storage keys from ordinary API output. Request logs do not include bodies, cookies, query parameters, or document contents.

No approved retention period, purge/anonymization process, legal hold policy, audit export policy, or centralized redaction policy is configured. Account deletion cascades ordinary owned records, but historical audit retention behavior requires an explicit product/privacy decision. No compliance certification is claimed.
