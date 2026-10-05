# Prompt 169 — Read-Only Reconciliation Design

`scripts/reconcile-read-only.py` is a bounded, operator-invoked diagnostic. It refuses to import application settings or open a session until all three explicit confirmations are present:

```powershell
$env:RECONCILE_READ_ONLY = "YES"
$env:RECONCILE_TARGET_LABEL = "approved-synthetic-or-approved-local"
$env:RECONCILE_APPROVAL = "READ_ONLY_APPROVED"
& .venv\Scripts\python.exe scripts\reconcile-read-only.py
```

The output is JSON with a redacted target description, entity counts, duplicate agency memberships, and at most 100 missing resume objects. It does not call `add`, `delete`, `commit`, migration, or repair code. Queries are bounded with `yield_per(200)` and findings are capped.

This is logical read-only behavior, not a database privilege boundary. Operators must use a database account with read-only permissions, an approved target label, and an environment with an appropriate statement/resource timeout. The script does not run at application startup and does not recursively inventory or mutate storage.
