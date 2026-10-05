# Prompt 171 — Frontend Search Integration

`Jobs.tsx` stores filters in URL query parameters, resets the page when a filter changes, debounces free-text search by 280ms, exposes loading/empty/error states through `LoadState`, and renders bounded pagination controls from `total` and `page_size`. Job edit/import and ignore actions reload the list. `useQuery` creates an `AbortController` per path and ignores stale responses after cleanup.

No client-side result cache or optimistic job mutation was added. Saved views use local storage for query strings only. Responsive table behavior and visual layout are covered by the existing frontend build/test workflow; a new browser performance run was not performed for this prompt.
