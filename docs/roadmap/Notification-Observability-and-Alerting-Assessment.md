# Notification Observability and Alerting Assessment

Persisted task, email, delivery, event, and error fields provide local state inspection. The application has health and operational endpoints, but no verified centralized notification metrics, provider dashboards, paging route, or alert delivery in this environment.

Recommended measures are notification creation rate, pending age, delivery attempts, provider acceptance/rejection, retry and terminal failure counts, suppression count, and worker availability. These should be aggregated without logging message bodies, addresses, tokens, or resume/application details.
