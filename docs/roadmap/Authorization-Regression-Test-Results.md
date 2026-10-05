# Authorization Regression Test Results

Executed:

```text
.venv\Scripts\pytest.exe tests\test_marketplace.py -q
.venv\Scripts\ruff.exe check backend\api\agency.py tests\test_marketplace.py
```

Both passed sequentially with the existing Starlette/httpx deprecation warning. The regression verifies deterministic agency context selection for both `agency_membership` and `current_agency` when membership timestamps are equal.

No production permissions or records were changed. Browser authorization, MySQL concurrency, membership-removal, and full resource matrix tests remain unrun.
