# Email Consent, Suppression, and Privacy Assessment

Optional outreach requires contact consent and exact recipient matching. Matching notifications honor the `high_match_notifications` preference; email notification creation is conditional on the configured preference and SMTP availability. Draft generation is disabled without consent and remains unauthorized until an explicit send action.

Security messages and optional recruitment outreach are separate code paths. Templates reject unknown variables, and message construction uses the standard email library. Credentials are decrypted only for provider authentication and are not included in normal logs. Live suppression, bounce processing, unsubscribe handling, and provider compliance behavior are not configured or verified.
