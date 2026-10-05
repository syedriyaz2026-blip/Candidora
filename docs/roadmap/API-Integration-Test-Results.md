# API Integration Test Results

The sequential focused suite `.venv\Scripts\pytest.exe tests\test_api.py tests\test_marketplace.py tests\test_oauth.py -q` passed with the existing Starlette/httpx warning. Sequential workflow suites also passed in Prompt 147. Coverage includes candidate profile/resume/jobs/applications, agency moderation/review, interviews/offers, OAuth, direct authorization, validation limits, and response filtering.

Not run or unverified: browser E2E, hosted CI, MySQL concurrency, Redis/Celery processing, live SMTP/OAuth delivery, restricted job providers, and external integration sandbox behavior. No real notifications were sent.
