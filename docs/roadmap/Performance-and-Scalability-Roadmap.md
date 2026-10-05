# Performance and Scalability Roadmap

No current benchmark establishes a production capacity target. The historical MySQL run proves functional integration, not scale. Do not claim latency, throughput, or user-volume guarantees.

## Benchmarks to establish

Measure p50/p95/p99 latency and error rate for health, job listing/search, dashboard, resume upload/parse, application submit, agency pipeline, and notification reads. Measure import and matching throughput, worker task age, DB pool use, storage growth, and frontend initial load using synthetic data at documented sizes.

## Candidate targets for review

Propose, do not treat as requirements: API read p95 under 500 ms at a staging baseline, write p95 under 1 second excluding external providers, readiness under 1 second, and no duplicate lifecycle events under controlled concurrency. Product/operations owners must accept targets after measurement.

Smallest optimizations: verify pagination/result limits, inspect slow queries before adding indexes, bound parser resources, and tune worker concurrency only after evidence. Do not introduce microservices, caches, or databases without a measured bottleneck and cost review.
