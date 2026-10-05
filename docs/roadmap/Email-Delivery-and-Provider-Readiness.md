# Email Delivery and Provider Readiness

Supported paths are SMTP and OAuth-backed Gmail/Outlook client code. SMTP requires configured host/from values, an owned encrypted connection, and TLS in production. Contact consent and recipient matching are checked before delivery. Send authorization is explicit.

The worker claims queued messages with a compare-and-set update, persists `SENDING`, and records provider acceptance as `SENT`. Refusal or an exception records an error; ambiguous interruptions become `ACTION_REQUIRED` and are not automatically resent. No live SMTP/OAuth provider or real recipient was contacted, so live acceptance, bounce, and delivery evidence remain unverified.
