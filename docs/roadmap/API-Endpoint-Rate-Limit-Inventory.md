# API Endpoint Rate Limit Inventory

| Endpoint category | Auth | Cost/risk | Current control | Status |
|---|---|---|---|---|
| Login/register | Public | High brute-force/account abuse | `AuthAttempt` per direct client peer, 20 per 15 minutes | PARTIAL; process-independent DB counter, no distributed ingress policy |
| Resume upload/reparse | Candidate | High CPU/memory/storage | Request/file limits, parser page/expansion/text bounds, ownership | PARTIAL; no per-user upload/storage quota |
| Jobs/search/listing | Public/authenticated | Medium query load | Page-size bounds and query limits | IMPLEMENTED locally |
| Applications | Candidate | Side effects/duplication | Unique user/job, lifecycle checks, daily role quota | IMPLEMENTED locally |
| Provider/source tests | Owner/agency | External cost | Hourly/daily quota and ownership | IMPLEMENTED locally |
| Email drafts/delivery | Candidate owner | External messaging | Consent, authorization, daily quotas, task attempts | IMPLEMENTED locally; live provider unverified |
| Admin/workflow actions | Admin/agency | Privileged state changes | Server-side role/membership guards, bounded pages | PARTIAL; no general request limiter |
| Health/readiness | Public/authenticated | Low | Small responses; no expensive payload | IMPLEMENTED locally |
