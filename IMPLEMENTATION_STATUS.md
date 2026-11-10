# Implementation status

**As of 2026-11-11**

| Capability | Status |
|---|---|
| Candidate, agency, company and HR foundations | Implemented baseline |
| Direct/agency recruitment and consent boundary | Implemented baseline |
| Candidate-to-employee onboarding bridge | Implemented baseline |
| Cross-module relationship ledger | Implemented in this pass |
| Enterprise service catalogue and entitlement activation | Implemented in this pass; 27 directive modules seeded through one hierarchy |
| Marketing service marketplace and SEO pages | Implemented in this pass; 27 static service pages, JSON-LD, sitemap, robots, canonical and social metadata |
| Unified configurable workflow builder | Partial; versioned definitions exist, normalized builder remains |
| Staffing-provider/client deployment | Partial |
| Full frontend relationship workspace | Not yet implemented |
| MySQL/concurrency/provider/load release evidence | Pending |

The repository is not represented as fully complete against the master prompt. The roadmap tracks the remaining work.

## This development cycle

- Added `service_catalogue_items` and `service_entitlements` with a self-referential hierarchy that can grow from category/service into feature, workflow, task, and deliverable nodes.
- Added an idempotent seed in `backend/service_catalogue.py` and `scripts/seed-service-catalogue.py` for all 27 directive modules.
- Added public catalogue and entitlement APIs with subscription and RBAC checks; sensitive activation remains approval-gated at the service-policy layer.
- Added a build-time marketing service marketplace plus one crawlable page per module with unique metadata, `Service`/`CollectionPage`/`BreadcrumbList` JSON-LD, canonical URLs, sitemap entries, and robots rules.
- The result is a foundation and coverage surface, not a claim that every module is production-ready; domain-specific workflows still remain partial where the roadmap says so.
