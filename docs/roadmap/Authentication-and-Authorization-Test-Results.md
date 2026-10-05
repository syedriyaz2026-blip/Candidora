# Authentication and Authorization Test Results

Focused command: `.venv\Scripts\pytest.exe tests\test_api.py tests\test_marketplace.py tests\test_oauth.py -q` — passed sequentially, with the existing Starlette/httpx deprecation warning.

Verified behaviors include registration/login/logout, invalid and duplicate account handling, session cookie protections, CSRF and origin checks, OAuth state/PKCE handling, candidate-to-admin/agency denial, private resume cross-tenant denial, foreign job/application denial, agency verification gates, deterministic multiple-membership context, and tested admin moderation.

The source uses `account_type` (`candidate`/`agency`) plus `is_admin`; Admin and Super Admin are not distinct backend roles. Remaining gaps include complete manager/recruiter permissions, membership removal effects, every protected interview/report/export route, session-expiry timing under controlled clocks, MFA/SSO/recovery, and production rate-limit/distributed-session behavior.
