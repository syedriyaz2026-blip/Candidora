# Configuration

Application preferences are controlled in the UI: profile, resumes, role titles/skills/keywords/locations/work mode/experience/salary, exclusions, source selection, match threshold, daily limits, matching weights, answer bank, contacts, email templates, schedules and theme.

Infrastructure configuration remains operator-controlled in `.env`: database URL and its explicit host allowlist, MySQL pool size/overflow/timeout/recycle settings, Redis URL, JWT secret, Fernet encryption key, allowed frontend origin, secure-cookie mode, registration policy, encrypted-file storage path, upload size, session lifetime, SMTP host/port/from/TLS, Google/Microsoft OAuth client credentials and daily email limit. `DATABASE_ALLOWED_HOSTS` is a JSON list; it defaults to loopback hosts, while the Compose examples explicitly allow only the `mysql` service hostname. These secrets and transport settings must not be exposed as ordinary user-editable fields. Keep the aggregate pool budget across API replicas below the database connection limit. See EmailOAuth.md for exact provider redirect URIs and scopes.

Run `python -m backend.bootstrap` to generate secrets. An existing `.env` is preserved. Production rejects non-MySQL databases, insecure cookies and HTTP frontend origins. Use a trusted HTTPS reverse proxy.

All salary amounts are annual amounts in the configured currency. No currency conversion is guessed. Unknown salary/experience/work-mode data is disclosed and omitted from score weighting. Select relevant sources on each role. A disabled source is skipped even if selected. Independent role daily limits use UTC periods; daily run time uses the schedule's IANA timezone.

Matching changes apply to future discovery or an explicit recalculation. Existing stored explanations retain the weight snapshot used when computed. Rules are deterministic and explainable; no API key or paid AI service is assumed.
