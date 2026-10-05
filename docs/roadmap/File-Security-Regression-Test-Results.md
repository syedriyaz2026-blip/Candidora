# File Security Regression Test Results

Executed sequentially with the repository virtual environment:

```text
.venv\Scripts\pytest.exe tests\test_api.py tests\test_extended_api.py -q
passed (100%); one existing Starlette/httpx deprecation warning
```

The suite covers valid TXT/DOCX/PDF uploads, malformed PDF rejection, oversized request handling, typed parsed-field validation, encrypted/missing storage behavior, default/archive rules, and cross-user download/delete isolation. Tests use synthetic fixtures only; no production data or external provider was contacted.
