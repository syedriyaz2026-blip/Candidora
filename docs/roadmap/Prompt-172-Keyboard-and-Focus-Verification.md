# Prompt 172 — Keyboard and Focus Verification

Native buttons, links, inputs, selects, textareas, and dialogs provide the primary keyboard behavior. `:focus-visible` outlines are defined for buttons and links; form controls receive a visible focus border and ring. The skip link targets `#main-content`, which is programmatically focusable.

`Modal` calls `showModal()`, focuses the first form control, closes on Escape, and restores the previously focused element. Native modal behavior supplies the modal focus boundary. Mobile navigation has labeled open/close buttons and a keyboard reachable scrim close action.

Automated keyboard traversal across every route, screen-reader focus announcement, and physical keyboard testing were not available in this environment. No keyboard trap was confirmed by static inspection.
