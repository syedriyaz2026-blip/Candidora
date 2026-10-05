# Prompt 166 Lifecycle Failure Recovery Verification

Application submission, interview start/progress/complete/cancel, offer decision, agency review, task retry, and invalid-state guards are covered by synthetic API/workflow tests. Fresh-read and duplicate behavior pass in the local fixture scope.

Concurrent lifecycle transitions, MySQL isolation, membership revocation during an operation, and stale background work after deletion remain unverified. No undocumented status was added.
