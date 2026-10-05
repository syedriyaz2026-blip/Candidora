# Audit Trail Regression Test Results

Executed sequentially:

```text
.venv\Scripts\pytest.exe tests\test_api.py tests\test_marketplace.py tests\test_workflows.py tests\test_email.py -q
```

Result: passed at 100%; one existing Starlette/httpx deprecation warning.

The suite covers admin and agency access boundaries, protected workflow actions, authentication/session behavior, account/resource workflows, email operations, and synthetic audit creation used by those paths. It does not prove immutable storage, complete failed-attempt event coverage, MySQL transaction failure behavior, or centralized log delivery.
