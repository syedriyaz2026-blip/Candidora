# Prompt 172 — Design System and CSS Audit

The design system is tokenized in `frontend/src/styles.css`: DM Sans/Manrope typography, green accent tokens, surface/text/line colors, radii, shadows, spacing through component rules, and motion variables. Layout uses grid/flex, a 241px desktop sidebar, a mobile drawer at 720px, and additional 980/1200/420px adjustments. Tables use `.table-wrap { overflow-x: auto; }` where wide content requires it.

Reusable primitives include `Button`, `Field`, `Modal`, `LoadState`, `Badge`, `Score`, `Empty`, `Toggle`, `Panel`, and `SectionLink`. Focus-visible styles, disabled states, dark-theme tokens, print rules, and reduced-motion rules already exist. No global overflow hiding or UI framework replacement was introduced.

Potential follow-up: contrast should be measured from rendered computed colors, especially muted text, disabled states, and dark-theme combinations. Static inspection alone does not establish WCAG conformance.
