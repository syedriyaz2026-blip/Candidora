# External Side Effect and Idempotency Assessment

Database writes and external effects are separate. Email delivery records move through queued/sending/sent or failed states, while provider and source adapters can fail independently. Resume storage uses compensating unlink if metadata persistence fails. Notification creation uses a deterministic dedupe key, but the lookup and insert are not atomically unique under concurrent requests.

The architecture provides at-least-once or best-effort behavior in these paths. Exactly-once email/provider execution is not claimed. No real email, interview provider, or external API was called during this audit.
