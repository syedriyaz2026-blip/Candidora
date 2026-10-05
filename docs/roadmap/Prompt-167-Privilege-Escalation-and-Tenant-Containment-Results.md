# Prompt 167 Privilege Escalation and Tenant Containment Results

Security regression command:

```text
.venv\Scripts\pytest.exe tests\test_api.py tests\test_marketplace.py tests\test_extended_api.py tests\test_extended_engines.py -q
```

Result: passed; existing Starlette/httpx deprecation warning. Synthetic tests cover direct API denial for anonymous users, unrelated candidates, agencies, admin routes, private resumes, notifications, and provider/resource ownership. Full interview/report/task/export matrix and revocation race remain unverified.
