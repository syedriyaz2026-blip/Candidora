# Notification Architecture and Event Inventory

| Event | Recipient | Channel | Persistence / evidence | Status |
|---|---|---|---|---|
| Application submitted | Candidate | In-app; optional email delivery record | Notification and delivery rows in same DB transaction; provider delivery unverified | PARTIALLY IMPLEMENTED |
| Interview workflow events | Candidate / agency user | In-app | Business handlers create notification rows transactionally | IMPLEMENTED locally |
| Matching/discovery result | Candidate | In-app; optional email delivery row | `notify()` with preference check and dedupe key | PARTIALLY IMPLEMENTED |
| Outreach draft | Authorized contact only | Email draft | Explicit consent and authorization; no automatic send | IMPLEMENTED |
| Email delivery | Contact | SMTP/OAuth path | `EmailMessage` and `EmailEvent`; provider acceptance only | CONFIGURED BUT UNVERIFIED |
| Password/OAuth security flows | Account owner | Existing auth flow | Tokenized auth records; live mail unverified | PARTIALLY IMPLEMENTED |

The worker is a local polling worker using database tasks. Redis/Celery definitions exist but are not proven operational here.
