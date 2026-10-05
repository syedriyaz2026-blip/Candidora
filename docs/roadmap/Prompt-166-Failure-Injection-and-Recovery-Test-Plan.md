# Prompt 166 Failure Injection and Recovery Test Plan

Safe local injection uses mocked parser/provider failures, stale ORM/task states, conditional claims, quota rejection, validation failures, and synthetic SQLite fixtures. Targeted command executed:

```text
.venv\Scripts\pytest.exe tests\test_email.py tests\test_engines.py tests\test_extended_engines.py tests\test_extended_api.py tests\test_workflows.py -q
```

Result: passed; existing Starlette/httpx deprecation warning. Real database outage, filesystem exhaustion, worker crash, Redis outage, and live provider failure were not injected.
