# Agency and Recruiter Portal — Repository Audit

## Baseline findings

### Existing strengths

- Agency registration, membership, invitations, RBAC roles, admin decisions, contracts, job shares, candidate applications, pipelines, interviews, calendar sync, offers, and candidate sharing already existed.
- Company-owned jobs already carried a hiring mode and could be explicitly assigned to an agency through an active contract.
- Candidate lifecycle and privacy primitives already existed, including share-consent rows, revocation, onboarding, and employee source links.

### Gaps found and addressed

| Gap | Evidence before implementation | Resolution |
| --- | --- | --- |
| Dashboard contract | `Agency.tsx` called `/agency/dashboard`, but no agency route existed | Added dashboard counters and funnel metrics |
| Verification lifecycle | Profile stored an unstructured `verification_info` object only | Added verification read/update/submit workflow and required-field validation |
| Sourcing workspace | Applications were the only agency candidate workspace | Added `AgencyCandidate` and sourcing endpoints |
| Consent requests | Consent was only a direct candidate action | Added `AgencyConsentRequest`, candidate decision endpoints, notifications, scope/types, and expiry support |
| Formal submissions | Application status carried agency submission state | Added `AgencyCandidateSubmission` with provenance, visibility, duplicate, and handover state |
| Company-job isolation | Agency applications queried all applications for a shared job | Filtered company-owned access by agency source plus active granted consent |
| Company offer authority | Agency offer path was not explicitly blocked for company-owned jobs | Company-owned agency offer attempts now return 403; company offer endpoint remains authoritative |
| Placement and fees | No placement/handover/replacement record existed | Added `AgencyPlacement` and company confirmation plus contract fee calculation |
| Recruiter role scope | Membership had a role but no scope fields or update endpoint | Added scoped membership fields and role/activation update endpoint |
| Frontend coverage | Agency screen had no sourcing, consent, submission, placement panels | Added operational panels; candidate portal now shows consent requests |

## Remaining risks

- Contract revisions now create an auditable draft-history event; agency-side approval is still required before a revised contract becomes active.
- Invoice readiness and replacement-period expiry are handled locally through explicit agency actions. A third-party invoice provider is intentionally out of scope under the local-only database/runtime requirement.
- Candidate contact visibility is now redacted per submission unless the active candidate consent includes `CONTACT_CANDIDATE` or `SHARE_CONTACT_DETAILS`; broader profile fields should receive the same projection review before production use.
- Existing agency-owned jobs intentionally retain the legacy recruiter offer workflow; only company-owned jobs are company-authoritative.
- Full MySQL/production migration, browser, and deployment gates still need to run in an isolated environment.
