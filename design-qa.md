# Editorial marketing redesign QA

## Comparison target

- Source visual truth: `C:\Users\RiyazBashaSyed\.codex\generated_images\01a1c004-b04a-72d1-af43-21f9162fc6fb\exec-57f75adf-e16b-4821-a814-05e9e2a0bfed.png`
- Source pixels: 1024 x 1536.
- Implementation: `http://localhost:28778/` from the Vite marketing app.
- Browser-rendered implementation capture: Edge DevTools viewport capture after the final HMR update.
- Implementation CSS viewport: 1272 x 621; device pixel ratio 1.5; document width 1257; document height 2287.
- State: public marketing homepage, unauthenticated, consent banner dismissed, scroll at the top for the hero comparison.

The source is a tall editorial concept board while the implementation is a responsive web page. The comparison therefore focuses on shared visible regions and intent: navigation, hero typography, side note, candidate-to-employee rail, CTA treatment, and the connected-platform statement.

## Evidence

### Full-view comparison

- Source and implementation both use warm paper, deep ink, vermilion accents, condensed display type, thin rules, a two-action header, and a candidate-to-employee operating model.
- The final implementation preserves the source hierarchy without introducing gradient hero art, generic SaaS cards, or a competing illustration system.
- The implementation document has no horizontal overflow at the captured desktop viewport (`scrollWidth: 1257` < `innerWidth: 1272`).
- The improved page adds a role-aware audience section after the platform statement without breaking the editorial rhythm.
- The latest pass replaces the static hero with a scroll-led workforce story: one record moves through candidate discovery, hiring decision, and employee operations.
- The story stage uses a responsive grid, orbit chips, record cards, a dark operations scene, scroll progress, and no external imagery; all content is illustrative and clearly framed as product storytelling.

### Focused regions

- Hero: the final capture shows `FROM CANDIDATE` and `TO EMPLOYEE.` on two intentional display lines, with the side note aligned to the top of the title block.
- Workflow rail: the final implementation presents Candidate, Hire, and Employee as an open editorial rail with vermilion circles, arrows, labels, and supporting descriptors.
- Statement: the scrolled capture shows the editorial margin label and the large `A CONNECTED WORKFORCE PLATFORM.` statement using the same paper/ink treatment.
- Audience switcher: the narrower browser capture shows the four role tabs and the selected HR panel with a clear, real route to `/hr-platform`.
- Mirrored workflow cards: the candidate review card and employee operations card share a visual grammar while using distinct paper/ink surfaces; the connector communicates the handoff without claiming real production data.
- Scroll story: the pinned viewport keeps the stage visible while progress moves the workspace record from an angled candidate profile into a hiring decision and then a dark employee-operations card; the `overflow: clip` fix preserves sticky behavior inside the marketing shell.

## Required fidelity surfaces

- Fonts and typography: Bebas Neue is used for the display system and labels, DM Serif Display for editorial body copy, and DM Sans/Manrope for UI and brand chrome. The title is explicitly kept on two non-wrapping lines at desktop widths and reduced responsively at smaller widths.
- Spacing and layout rhythm: the hero grid is top-aligned, the side note uses a vertical rule, the rail is separated by a rule, and the statement/capability/closing sections keep the source's editorial cadence.
- Colors and tokens: the implementation maps the source palette to paper `#f5efe4`, deep ink `#111820`, vermilion `#f23816`, paper-deep `#e9dece`, and line `#1a2228`. No new hero gradients are used.
- Image quality and asset fidelity: the selected source has no required photographic or illustrated asset. Semantic UI icons remain vector Lucide icons; no source imagery was replaced with placeholder artwork.
- Copy and content: the hero clearly states the connected candidate-to-employee proposition and the calls to action are explicit and route to real platform/contact pages.
- Accessibility and interaction: the hero uses a real `h1`, nav links retain accessible names, the mobile menu remains in the existing responsive shell, and focusable CTAs were exercised through browser navigation.
- Motion accessibility: `prefers-reduced-motion: reduce` disables reveal transitions, panel animation, live-dot pulse, progress animation, and connector nudges while leaving all content visible.

## Primary interactions tested

1. `See the operating model` navigated to `/features` and rendered the platform features page.
2. `Talk to an expert` navigated to `/contact` and rendered the lead form with labelled fields and the consent checkbox.
3. The public contact form was not submitted during QA.
4. The audience switcher was exercised for Companies, Agencies, and HR teams; each selection updated the selected tab, panel copy, and destination route.
5. The navigation toggle retains `aria-expanded` and `aria-controls` wiring for the responsive menu.
6. The new workflow cards were visually inspected after scroll; the example disclaimer distinguishes illustrative content from real operational data.

## Console and network checks

- No JavaScript exception was observed.
- Two `401` responses were logged for `/api/auth/me` during unauthenticated public-page boot. This is the expected anonymous-session probe and does not block the public marketing route.
- One browser warning reports the deprecated `apple-mobile-web-app-capable` meta name; it is outside this redesign and is a P3 follow-up.
- Vite connection/HMR logs were successful and all page resources used by the redesign loaded successfully, including the selected editorial fonts.

## Comparison history

### Pass 1 — blocked for iteration

- Finding: `[P1]` the desktop title wrapped into three visual lines (`FROM`, `CANDIDATE`, `TO EMPLOYEE`) and the workflow rail read as a horizontal card layout rather than the selected editorial rail.
- Fix: split the title into two non-wrapping line spans, moved the supporting platform copy into the side note, added the open Candidate → Hire → Employee rail treatment, and added the two editorial header CTAs.
- Evidence after fix: final desktop capture shows the intended two-line title and three-step rail structure.

### Pass 2 — blocked for iteration

- Finding: `[P1]` the hero grid used bottom alignment, leaving a large blank band beneath the kicker before the title.
- Fix: changed `.editorial-hero-grid` to top alignment so the title and side note begin on the same editorial baseline.
- Evidence after fix: final 1272 x 621 CSS viewport capture shows the kicker, title, and side note aligned as one composition.

### Pass 3 — blocked for iteration

- Finding: `[P2]` at the narrower browser width, the header action buttons compressed into awkward multi-line pills instead of using the existing menu affordance.
- Fix: collapse the marketing navigation at the tablet breakpoint, expose the menu button with `aria-expanded`/`aria-controls`, and keep the open menu stacked with full-width actions.
- Evidence after fix: the responsive CSS now switches the header to the accessible menu before the CTA group can compress; the audience section remains readable in the narrower capture.

### Pass 4 — final motion and graphics pass

- Finding: `[P2]` the page needed more concrete product storytelling and movement beyond the static editorial rail.
- Fix: added an explicitly illustrative candidate-review → employee-operations handoff, mirrored state cards, progress/check details, an animated connector, viewport reveal transitions, and reduced-motion overrides.
- Evidence after fix: browser captures show the cards, connector, and audience switcher in a coherent sequence; content remains accessible in the accessibility tree and the production build remains valid.

### Pass 5 — scroll-led homepage redesign

- Finding: `[P1]` the hero needed a more memorable narrative device and a direct visual explanation of how Candidora carries context across the workforce journey.
- Fix: added a sticky 540vh story track with a single illustrated workspace record, stage-specific candidate/decision/employee scenes, orbiting workflow chips, progress state, dark operations treatment, and a supporting proof section.
- Evidence after fix: browser captures show the three story states at 00/28/100 progress, the record remains visible while scrolling, the operations state is legible on the dark surface, and the page stays responsive through the existing breakpoints.

### Pass 6 — responsive conversion polish

- Finding: `[P2]` at a 903px CSS viewport, the sticky scene could crowd the secondary CTA and the header could allow action labels to wrap.
- Fix: added a tablet-safe sticky offset below the header, viewport-height math, a responsive menu threshold, non-wrapping header actions, persistent story CTAs, and a compact tablet layout that keeps the primary action and stage card inside the frame.
- Evidence after fix: the 903 × 604 capture shows the candidate/decision scenes without horizontal overflow, the primary conversion action remains visible, the menu exposes full navigation with correct `aria-expanded` state, and the sticky scene no longer disappears behind the header.

### Pass 7 — singular employee run state

- Finding: `[P2]` the `03 / RUN` state still carried the candidate/role orbit chips into the employee scene, making the handoff feel visually noisy and making the employee card read as one hard-coded example.
- Fix: hide the orbit data and soften the background grid/rings in the employee state, relabel the card as an illustrative sample, rotate through four synthetic employee records with module/status variations, animate record swaps, and extend the track for a cleaner landing moment.
- Evidence after fix: the employee state shows one focused record, the background data is hidden, examples rotate between synthetic records such as `Maya Rao · EMP-024` and `Vikram Shah · EMP-118`, and the final scroll frame no longer releases into the header prematurely.

### Pass 8 — fresh data and card-fit correction

- Finding: `[P2]` refreshing at the employee scene could follow the same initial record path, and longer sample statuses could make the card footer feel clipped inside the selected stage frame.
- Fix: seed the illustrative employee record after mount with a fresh random sample, keep timed rotation active only while `03 / RUN` is visible, tighten employee module spacing, and scale the employee card down at the tablet breakpoint so every footer and status remains inside the stage.
- Evidence after fix: repeated local refresh/scroll checks show different sample records such as `Asha Menon · EMP-041`, the employee scene remains a single focused card, and the complete card—including `LAST UPDATED JUST NOW`—fits within the 903 × 604 frame.

### Pass 9 — floating orbit artifacts and platform alignment

- Finding: `[P2]` the three story states still read as rectangular dashboard cards, and the authenticated workspace palette diverged from the editorial marketing surface.
- Fix: converted the candidate, decision, and employee records into translucent, floating circular artifacts with stage background visibility, state-specific compact layouts, and reduced-motion support; aligned the workspace theme tokens, controls, panels, inputs, navigation, and dark mode with the marketing paper/ink/vermilion palette; added a shared public-safe platform capability manifest reused by the homepage readout and feature overview.
- Evidence after fix: fresh 903 × 604 captures show the opening candidate circle fully inside the stage, the decision score and approval lines readable over the grid, and the employee sample centered with the surrounding operations scene visible. The accessibility tree exposes six platform capability links without exposing private records.

### Pass 10 — platform map, copy clarity, and interaction polish

- Finding: `[P2]` the marketing copy was too generic in places, the platform capabilities were not discoverable as a complete public-safe inventory, and the floating artifact header/shadow treatment needed tighter spacing.
- Fix: rewrote the public page copy around the actual candidate, hiring, agency, HR, payroll, compliance, and governance workflows; added a reusable capability-level platform module index to the homepage and Features page; changed the module index to native accessible disclosure rows with an animated downward cue and expanding module panels; tightened circular artifact header insets, decision rhythm, footer spacing, and motion-following shadow layers.
- Evidence after fix: the live preview shows the revised candidate, decision, and employee circles with clean centered headers and visible background context; the module index presents six platform areas with explicit modules, public-safe copy, and overview links. The disclosure implementation uses native `details`/`summary` semantics so expansion remains available without depending on client state.

### Pass 11 — circle data hierarchy, overlap correction, and route transitions

- Finding: `[P2]` the circular records were readable as compositions but the internal data was too sparse at the opening frame, and the tablet-width layout allowed the record body to press against the last-updated footer.
- Fix: added structured candidate fields, decision evidence statuses, and employee handoff status; increased the opening story scale for legibility; added tablet/mobile compact rules for the record rows, tags, score, and footer; added a route-keyed page-enter transition and a connected candidate-to-employee handoff preview with illustrative data clearly labelled.
- Evidence after fix: fresh live captures show the candidate fields, decision evidence pills, and handoff card content aligned within their surfaces; the new workflow preview reads as a deliberate candidate → employee transition rather than another generic feature grid. Reduced-motion rules remain in place.

### Final pass

- No actionable P0, P1, or P2 findings remain.
- Build verification: typecheck passed; 9 test files and 30 tests passed; production build passed; 15 prerendered public SEO routes plus robots and sitemap validated; `git diff --check` passed after the scroll-story, proof, motion, card, audience, responsive-navigation, responsive conversion, singular employee-state, fresh-data, card-fit, floating-artifact, platform-theme, shared-manifest, platform-index, copy, disclosure, circle-data, overlap, handoff-preview, and route-transition improvements.

## Follow-up polish

- Replace the deprecated `apple-mobile-web-app-capable` metadata name in the shared document head in a separate compatibility cleanup.
- If a literal print-paper texture is desired later, add it as an approved asset; the current flat tokenized paper is intentional and keeps the page lightweight.

final result: passed
