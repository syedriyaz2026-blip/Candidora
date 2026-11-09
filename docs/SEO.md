# Candidora SEO implementation

## Scope

The public site is implemented as a React/Vite surface with a reusable `SEO` component in `frontend/src/seo.tsx`. It updates the document title, description, robots directive, canonical URL, Open Graph fields, Twitter/X fields, locale, site name, and JSON-LD without exposing authenticated workspace data.

The backend owns the public job projection in `backend/api/public.py`. It returns only fields approved for public job pages and filters out private, paused, closed, agency-only, expired, and deadline-passed jobs. The normal authenticated `/api/jobs` routes remain unchanged.

## Route inventory

### A. Public and indexable

`/`, `/for-candidates`, `/for-companies`, `/for-agencies`, `/hr-platform`, `/payroll-compliance`, `/features`, `/pricing`, `/about`, `/contact`, `/resources`, `/jobs`, `/faq`, `/privacy`, `/terms`, and active public job paths in the form `/jobs/{slug}-{id}`.

Public job details are backed by `/api/public/jobs/{id-or-slug-id}`. The API is disallowed in `robots.txt`; crawlers use the rendered page URL and sitemap.

### B. Public but noindex

`/404`-style fallback states and unavailable/expired job detail states use `noindex,nofollow,noarchive`. Query variants of `/jobs` use the canonical `/jobs` URL and do not receive separate sitemap entries.

### C. Authenticated and noindex

`/dashboard`, `/candidate`, `/candidate/onboarding`, `/candidate/privacy`, `/roles`, `/roles/new`, `/roles/{id}`, authenticated `/jobs`, authenticated `/jobs/{id}`, `/applications`, `/applications/{id}`, `/messages`, `/profile`, `/resumes`, `/sources`, `/connections`, `/billing`, `/contacts`, `/emails`, `/email-templates`, `/answer-bank`, `/scheduler`, `/automation`, `/companies`, `/notifications`, `/agency`, `/agency/jobs`, `/agency/applications`, `/agency/invitations/{token}`, `/company`, `/company/jobs`, `/company/applications`, `/hr`, `/people/self-service`, and `/settings`.

### D. Admin/internal and noindex

`/admin`, `/admin/users`, `/admin/organizations`, `/admin/agencies`, `/admin/audit-logs`, `/admin/workflows`, `/admin/platform`, and `/system-health` are protected by the existing role gates and receive `noindex,nofollow,noarchive` metadata after authentication.

Authentication helpers, recovery, and email-verification states (`/login`, `/reset-password`, `/verify-email`) are also noindex.

## Metadata and structured data

- Public marketing pages use unique titles in the `Page name | Candidora` format, unique descriptions, canonical URLs, `index,follow`, Open Graph, and Twitter/X metadata.
- Public pages use only supported JSON-LD: Organization, WebSite, WebPage/AboutPage/ContactPage, Service, BreadcrumbList, CollectionPage, and FAQPage where the same questions are visibly rendered.
- Public job details use JobPosting only from the safe public job projection. Salary, employment type, location, remote status, dates, and skills are included only when present in the real job record.
- No reviews, ratings, awards, fabricated prices, or unsupported claims are emitted.

## Indexing and deployment

- `frontend/public/robots.txt` and `frontend/public/sitemap.xml` provide a static build fallback.
- The FastAPI app provides dynamic `/robots.txt` and `/sitemap.xml`. The dynamic sitemap adds only currently eligible public jobs.
- Set `FRONTEND_ORIGIN` to the production HTTPS origin. Dynamic canonical URLs and the sitemap use that value; do not leave the example origin in production.
- Set `VITE_SITE_URL` to the same production origin before `npm run build`; the build hook rewrites the static robots and sitemap fallbacks with absolute URLs.
- The frontend Dockerfile receives `VITE_SITE_URL`, `VITE_CONTACT_EMAIL`, `VITE_ANALYTICS_ENDPOINT`, and `REQUIRE_SEO_ORIGIN` as build arguments. Production Compose defaults `REQUIRE_SEO_ORIGIN` to `true`, so replace the example origin before building the image.
- `npm run build` also prerenders route-aware HTML shells for all marketing routes under `dist/`, including route-specific titles, descriptions, canonicals, robots directives, and a no-JavaScript fallback heading.
- The postbuild validation fails when `REQUIRE_SEO_ORIGIN=true` is set without a real `VITE_SITE_URL`, or when any public route, canonical, robots directive, or sitemap entry is missing.
- The reverse proxy must route `/robots.txt`, `/sitemap.xml`, and the SPA fallback to the same application origin.
- The SVG social preview is intentionally local and exists at `/social-card.svg`; replace it with an approved raster asset if a social platform requires one.

## Privacy and analytics

Marketing analytics is now consent-gated in `frontend/src/analytics.ts`. The banner defaults to no tracking, stores a local grant/deny choice, allowlists only aggregate conversion fields, and never sends resumes, payroll, employee records, messages, application details, email addresses, names, or tokens. By default events stay in-page; set `VITE_ANALYTICS_ENDPOINT` to an approved first-party or edge collector to send them. The existing authenticated product analytics and privacy settings remain unchanged.

## Validation

```powershell
cd frontend
npm run typecheck
npm test -- --run
npm run build

cd ..
python -m compileall -q backend
pytest
```

Known limitation: dynamic public job detail pages are still client-rendered because their content changes at runtime. Marketing routes are build-prerendered; add server rendering only if dynamic job pages also need fully populated HTML before JavaScript.
