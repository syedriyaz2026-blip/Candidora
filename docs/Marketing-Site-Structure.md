# Marketing site structure

The public site follows the same navigation across all marketing pages:

- For candidates: `/for-candidates`
- For companies: `/for-companies`
- For agencies: `/for-agencies`
- HR platform: `/hr-platform`
- Payroll and compliance: `/payroll-compliance`
- Features: `/features`
- Pricing: `/pricing`
- Public jobs: `/jobs`
- Resources: `/resources`
- FAQ: `/faq`
- Contact: `/contact`

Every page has one visible H1, a useful introduction, at least one related internal link, and a relevant workspace or contact CTA. Legal pages are intentionally plain and do not make product claims beyond the implemented privacy boundary.

## Internal-link model

Home links to candidate, company, agency, HR, features, pricing, jobs, and the conversion path. Role pages link into the adjacent workflow: candidates to public jobs and features, companies to HR and contact, agencies to company collaboration and contact, HR to payroll/compliance, and payroll to HR/contact. Footer links provide stable access to resources, FAQ, privacy, and terms.

## Public job model

`/jobs` is a public, filterable landing page. Job detail URLs are canonicalized as `/jobs/{slug}-{id}` while the older authenticated `/jobs/{id}` route remains compatible for workspace users. Public detail pages link to the original employer application URL and show similar public jobs only.

## Accessibility and responsive behavior

The marketing header has a labeled mobile menu, the page structure uses semantic sections and headings, CTA links have descriptive text, FAQ uses native `details`/`summary`, and the layout collapses to one column below the mobile breakpoint. The existing global focus styles are reused.
