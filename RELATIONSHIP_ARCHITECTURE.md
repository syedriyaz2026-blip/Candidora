# Relationship architecture

CANDIDORA uses two layers:

1. Typed domain relationships for business invariants (`Application`, `CandidateShareConsent`, `AgencyCandidateSubmission`, `AgencyAssignment`, `AgencyPlacement`, `Offer`, `OnboardingCase`, `Employee`).
2. `EntityRelationship` as the auditable cross-module projection for subject → relationship → target, optionally scoped to a job/application/contract and linked to consent.

The ledger is not a replacement for domain state. A relationship read is only visible when the caller is a platform administrator, the caller's organization owns the edge, the caller belongs to the edge's agency, or the caller is one of the explicitly exposed user/candidate endpoints.
