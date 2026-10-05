# Prompt 163 Test Isolation and Fixture Audit

The test suite uses synthetic users and local SQLite fixtures, with test configuration isolated from the active application configuration. Resume storage is redirected through test settings/fixtures, and external providers are mocked. Sequential execution is important because parallel processes can race on shared SQLite schema setup.

True MySQL concurrency, browser E2E, distributed workers, and production storage remain separate environments. No fixture cleanup was directed at the active application database.
