# Prompt 164 Isolated Mutation Execution Design

The safe design is a temporary disposable copy or isolated worktree with a dedicated test environment, synthetic SQLite/MySQL target explicitly checked against an allowlist, live integrations disabled, and no production credentials. The runner must record source hashes, mutate only selected files, bound mutant count/time/parallelism, restore the copy in a `finally` path, and verify the original workspace hash is unchanged.

The workflow must refuse ambiguous database URLs, active application paths, missing test configuration, or unapproved provider settings. It was not implemented as an executable script because no approved mutation tool or existing testing-tools convention is available.
