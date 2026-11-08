# SEO technical checklist

## Implemented

- [x] Public marketing route inventory and private route classification
- [x] Reusable title, description, canonical, robots, Open Graph, Twitter/X, locale, and site-name metadata
- [x] `index,follow` on public pages and `noindex,nofollow,noarchive` on private/auth pages
- [x] Static and dynamic `robots.txt`
- [x] Static fallback and dynamic public-job `sitemap.xml`
- [x] HTTPS-aware canonical and sitemap origin through `FRONTEND_ORIGIN`
- [x] Clean public job URLs with legacy ID compatibility
- [x] Expired, closed, paused, private, and agency-only jobs excluded from the public projection and sitemap
- [x] JSON-LD for Organization, WebSite, WebPage variants, Service, BreadcrumbList, FAQPage, CollectionPage, and JobPosting where valid
- [x] Local social preview asset, favicon, manifest, language declaration, and app icons
- [x] Public 404 and unavailable-job states
- [x] Semantic headings, descriptive links, mobile navigation, native FAQ controls, and existing focus states
- [x] Privacy-safe public job fields and no tracking integration without consent

## Deployment checks

- [ ] Replace `hello@candidora.example` on contact/legal pages with the production support/legal address
- [ ] Set an HTTPS `FRONTEND_ORIGIN` and verify canonical URLs in the deployed environment
- [ ] Set `VITE_SITE_URL` during the frontend build so static robots/sitemap fallbacks use the production origin
- [ ] Confirm the reverse proxy serves the dynamic sitemap/robots endpoints or intentionally uses the static build fallbacks
- [ ] Configure an approved social-card image if the target social networks do not accept SVG previews
- [ ] Run Lighthouse/PageSpeed against production and record LCP, INP, CLS, and mobile accessibility
- [ ] Add SSR/prerendering for public routes if server-side crawler HTML is required
- [ ] Submit the sitemap to each search console property and monitor indexing exclusions
- [ ] Define consent, opt-out, retention, and event governance before adding analytics

## Commands

```powershell
cd frontend
npm run typecheck
npm test -- --run
npm run build

cd ..
.venv\Scripts\ruff.exe check backend tests scripts workers scheduler
pytest
```
