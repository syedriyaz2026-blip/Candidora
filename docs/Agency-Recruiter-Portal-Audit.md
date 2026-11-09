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
| Contract immutability | Contract edits could overwrite the active commercial record | Added immutable `ClientContractVersion` snapshots, draft revision routes, and activation on approval |
| Invoice lifecycle | Placement fees had no operational invoice record or action history | Added `AgencyInvoice`, provider-event storage, agency/company finance actions, and finance-only projections |
| Recruiter assignment enforcement | Recruiter role membership did not prove assignment to a client/job/candidate | Added manager-approved `AgencyAssignment` scopes and enforced them for recruiter consent/submission actions |
| Collaboration privacy | Internal messages had no bounded business context or retention metadata | Added participant checks, context binding, attachment metadata validation, expiry, legal holds, and purge redaction |
| Reporting and SLA | No agency quality/response metrics or company-visible pipeline projection | Added scorecards, SLA targets, metrics, and stage-visibility-filtered company pipeline |
| Sensitive download evidence | Resume delivery did not produce a dedicated audit event | Added `resume.downloaded` audit events for authenticated and signed delivery paths |

## Remaining risks and release gates

- Contract revisions create auditable draft-history events; the designated commercial approver must still approve each revised contract before it becomes active.
- Provider-specific invoice synchronization is represented by provider IDs/events but requires a configured external billing provider and webhook credentials in deployment.
- Candidate contact visibility is now redacted per submission unless the active candidate consent includes `CONTACT_CANDIDATE` or `SHARE_CONTACT_DETAILS`; broader profile fields should receive the same projection review before production use.
- Existing agency-owned jobs intentionally retain the legacy recruiter offer workflow; only company-owned jobs are company-authoritative.
- The local MySQL rehearsal is guarded against concurrent runs because it resets only `jobagent_test`; hosted CI must run it with an isolated database service.
- Browser and production gates still require a deployed target, seeded identities, provider configuration, and container/hosted-CI credentials.
