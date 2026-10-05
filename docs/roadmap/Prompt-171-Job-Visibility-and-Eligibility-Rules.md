# Prompt 171 — Job Visibility and Eligibility Rules

The authoritative publication gate for agency jobs is `posting_type == "AGENCY"`, `lifecycle_status == "PUBLISHED"`, and `approval_status == "APPROVED"`, with `ignored == false` for discovery lists. Draft, submitted, rejected, closed, archived, and unapproved agency jobs are excluded from public discovery. Candidate-owned imported jobs are visible only to their owning candidate and may be ignored locally.

Direct candidate detail retrieval applies the same agency publication gate and returns 404 for an unpublished or foreign job. The public detail endpoint applies the same gate. Candidate application submission separately rejects closed/archived jobs and non-published agency jobs.

Existing checks and tests cover direct foreign access, injection-shaped search text, ignored jobs, and marketplace publication. There is no separate restricted-job state or eligibility policy beyond ownership, publication, and application-state checks. Dashboard and match summaries are derived from the candidate's stored records; they should not be interpreted as a second publication authority.
