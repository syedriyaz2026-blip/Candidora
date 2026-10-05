# Notification Regression Test Results

Executed sequentially:

```text
.venv\Scripts\pytest.exe tests\test_email.py tests\test_extended_api.py -q
```

Result: passed at 100%; one existing Starlette/httpx deprecation warning.

Covered behavior includes in-app notification listing/read state, pagination and deduplication, preference handling, SMTP acceptance recording, no duplicate resend after `SENT`, ambiguous provider failure requiring human review, consent rejection, stale send-claim protection, cancellation races, and unauthorized outreach drafts. No real messages were sent.
