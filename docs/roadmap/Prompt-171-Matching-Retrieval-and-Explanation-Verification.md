# Prompt 171 — Matching Retrieval and Explanation Verification

Matching is a deterministic weighted requirements engine in `backend/matching.py`, version `rules-v2`. It normalizes mandatory/preferred skills, experience, location, salary, work mode, education, keywords, and excluded terms from stored job requirements, profile, resume data, and matching configuration. Unknown criteria do not earn points; known weights are renormalized.

The result stores score, matched/missing skills, components, weights, known weight, concerns, exclusions, evidence, method, and an explicit statement that no semantic provider is configured. `backend/services.py` persists `Match` rows with an input hash and resume-version reference. Recalculation is explicit and import-time matching is synchronous in the inspected path.

Tests cover complete and incomplete data, substring-safe skill extraction, explanation fields, and stored match retrieval. Candidate and agency displays use the stored score/explanation. No weights were changed. Stale-result invalidation after every possible job/resume mutation and cross-dialect persistence behavior remain follow-up evidence items.
