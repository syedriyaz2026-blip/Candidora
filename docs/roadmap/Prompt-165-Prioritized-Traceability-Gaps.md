# Prompt 165 Prioritized Traceability Gaps

| Priority | Gap | Classification | Next action |
|---|---|---|---|
| P1 | File/database deletion reconciliation | Confirmed lifecycle risk | Design retryable cleanup with approved policy |
| P1 | Notification dedupe under concurrency | Confirmed design risk | Diagnostic then unique/idempotent decision |
| P1 | Full role/resource and revocation matrix | Verification gap | Isolated API matrix and MySQL concurrency |
| P1 | Distributed rate limiting/trusted ingress | Operational gap | Deployment architecture and shared limiter approval |
| P1 | Retention/anonymization/consent history | Policy gap | Product/privacy owner decision |
| P2 | Browser E2E and frontend stale-state coverage | Verification gap | Seeded browser run |
| P2 | Mutation and property testing | Tooling gap | Approved isolated tool |
