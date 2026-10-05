# Prompt 172 — Accessible Forms and Validation Results

Forms use native controls and the shared `Field` component for visible labels and optional hints. Required fields use native `required`; input types and min/max constraints are used where defined. API errors are surfaced through the shared action toast or page error state, and busy buttons prevent repeated submissions.

The backend remains the validation authority. The frontend does not bypass authorization or replace server checks. A full audit of every form's field-level `aria-invalid`, `aria-describedby` error association, and focus-on-error behavior was not completed. Those are the main form accessibility follow-ups.
