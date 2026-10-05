# API Abuse Regression Test Results

Executed sequentially:

```text
.venv\Scripts\pytest.exe tests\test_extended_engines.py tests\test_extended_api.py tests\test_email.py -q
```

Result: passed at 100%; one existing Starlette/httpx deprecation warning.

Covered behavior includes authentication throttling, request-size limits including chunked requests, pagination bounds, per-user quota enforcement, application duplicate protection, provider/source quotas, email authorization and retry limits, upload/parser bounds, and tenant isolation. Distributed limiter behavior, trusted-proxy deployment, sustained load, and live providers were not tested.
