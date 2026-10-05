# Database Integrity Regression Test Results

Baseline command executed from `D:\JOB_AGENT`:

```text
.venv\Scripts\pytest.exe tests\test_api.py tests\test_extended_api.py -q
```

Result: passed at 100%; one existing Starlette/httpx deprecation warning. The covered synthetic workflows include ownership boundaries, duplicate application behavior, interview idempotency/state guards, resume relationships, and request validation.

Static verification:

```text
.venv\Scripts\ruff.exe check backend\resume_parser.py backend\api\resources.py tests\test_api.py tests\test_extended_api.py
```

Result: `All checks passed!`
