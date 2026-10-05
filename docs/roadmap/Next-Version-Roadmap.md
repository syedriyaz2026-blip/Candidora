# Next-Version Roadmap

**Baseline date:** 2026-10-04  
**Release recommendation:** `BLOCKED — CRITICAL RISKS OR REQUIRED EVIDENCE MISSING`

## Executive summary

Job Agent has a working local candidate/agency workflow foundation: authentication, owned resources, resume handling, matching, applications, interviews, notifications, agency workflows, admin routes, tests, and a documented local runtime. The next version should first convert partial security, lifecycle, testing, and operational evidence into repeatable proof. New product features should wait until the release blockers are closed.

## Goals and non-goals

Goals: prove object-level authorization, make lifecycle transitions and notifications safe under concurrency, verify isolated MySQL/Redis/browser workflows, establish backup/restore and monitoring evidence, and close high-impact UI/accessibility gaps. Non-goals: speculative semantic AI, scraping restricted sites, proctoring, payments, microservices, major framework upgrades, or a visual rewrite.

## Milestones

1. **M1 Critical containment (P0/P1, 2–4 engineering weeks):** complete authorization matrix, concurrency/idempotency tests, upload safety tests, and migration safety review. Exit only with passing isolated tests and no confirmed critical risk open.
2. **M2 Core workflow reliability (P1, 3–6 weeks):** candidate-to-recruiter application/interview journey, truthful statuses, notification consistency, browser E2E, and provider fixtures. Exit with repeatable candidate and agency workflows.
3. **M3 UI/accessibility (P2, 1–3 weeks):** keyboard/focus/labels, responsive states, and critical-route regression checks. Exit with viewport and accessibility evidence.
4. **M4 Operations (P1, 3–6 weeks plus infrastructure lead time):** Redis/Celery recovery, centralized logs/metrics/alerts, backup restore, rollback rehearsal, and incident ownership. Exit with staging evidence.
5. **M5 Release candidate (P1, 1–2 weeks):** hosted CI, dependency/image checks, release smoke, security review, owner approval. Exit with all mandatory gates satisfied.
6. **M6 Future enhancements (P3/P4):** semantic matching, analytics, additional integrations, and advanced automation only after requirements and privacy/cost review.

Recommended sequence is M1 → M2 → M3 in parallel where safe → M4 → M5. External infrastructure and product-owner decisions are dependencies, not reasons to weaken gates.
