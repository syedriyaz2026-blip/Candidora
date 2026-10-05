# Candidora Design System v2

## Design direction

Candidora is a calm, trustworthy workspace for decisions that carry personal weight. The interface uses a light editorial hierarchy, restrained green accents, generous spacing, and clear action surfaces so users can understand what to do next without visual noise.

## System decisions

- **Surfaces:** soft neutral background, white content surfaces, subtle borders, and restrained elevation.
- **Typography:** large, compact page titles; readable body copy; uppercase labels only for navigation and metadata.
- **Actions:** one primary action per context, quieter secondary actions, visible disabled and busy states.
- **Forms:** 44px controls, stronger focus rings, visible labels, and consistent rounded geometry.
- **Data:** tables remain dense but readable, with uppercase headers, hover context, and horizontal containment on small screens.
- **Feedback:** status badges, live toasts, loading states, and dialogs use consistent radii and contrast.
- **Responsive behavior:** mobile prioritizes the next action, keeps search available, closes navigation after route selection, and lets wide data remain inspectable without page-level overflow.
- **Dark mode:** uses the same hierarchy and semantic colors with darker surfaces and preserved contrast intent.

## Implementation boundary

The redesign is implemented in the existing React and CSS system. No UI framework, backend contract, route, database schema, or authorization rule was replaced. Existing internal identifiers remain stable.
