# Performance Baseline Report

**Date:** 2026-10-04  
**Environment:** local Windows development runtime, API `127.0.0.1:8177`; no production load

## Bounded measurement

Thirty sequential requests were measured with PowerShell `Invoke-WebRequest` after the local process was already running. `/api/health` returned successful responses with observed median approximately 6.6 ms, minimum 5.2 ms, maximum 139.8 ms. `/api/ready` was requested against the already-running process and returned 404 because that process predates the readiness route; its timing is therefore not a readiness measurement and is excluded from performance conclusions.

This is a tiny liveness smoke sample, not a capacity benchmark. No concurrency, representative dataset, database query timing, memory/CPU profile, provider traffic, or production measurement was performed.

## Unmeasured

Candidate dashboard, job search/matching, resume parsing, application/interview transitions, agency pipelines, notifications, worker queue age, MySQL execution plans, pool utilization, frontend route loading, and storage growth require an isolated seeded environment and a repeatable benchmark harness.
