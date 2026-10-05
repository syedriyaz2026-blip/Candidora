# Prompt 172 — Semantic HTML and Landmark Results

The shell uses a skip link, `header`, `nav aria-label="Main navigation"`, `main#main-content`, footer, native buttons, links, forms, tables, labels, and native `dialog`. `Field` generates a stable ID and associates its label and optional hint with native input/select/textarea controls. `Toggle` exposes switch semantics and state.

Loading uses `role=status`; request failures use `role=alert`; toasts use status/alert roles; dialogs have labelled headings and Escape handling. Existing icon-only controls have accessible labels in inspected shared and shell components.

A complete rendered DOM audit of every lazy page was not executed. Decorative icon announcements and all table header relationships require browser/assistive-technology inspection before a full conformance claim.
