# Agency–company relationship gap report

## Existing controls

Company-owned jobs support hiring modes and agency shares. Shares are contract-bound, can be accepted/revoked, enforce deadlines and submission limits, and are used by agency submission checks. Candidate consent is required before an agency submission. Placement and commission/invoice records preserve commercial attribution.

## Gaps

- Agency/company access is still represented by several specialized tables and contracts; there was no cross-module relationship history for reporting and integrations.
- Staffing-provider/client deployment is represented only partially outside the agency placement model.
- Agency recruiter assignment and HR responsibility are not consistently projected into one graph query.
- Contract-expiry and concurrent submission race evidence is stronger in SQLite than in production MySQL.

## This pass

`entity_relationships` provides a tenant-aware relationship projection with `organization_id`, `agency_id`, `scope_type/scope_id`, `consent_id`, lifecycle status and revocation history. The API filters every read through record-level checks for platform, organization, agency and candidate access.

## Remaining work

Roll relationship writes into company share, agency submission, interview assignment, offer, onboarding, placement and staffing deployment transactions. Add MySQL row-lock tests before enabling high-volume concurrent submissions.
