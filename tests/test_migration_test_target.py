import pytest

from scripts.migration_test_target import migration_test_target


def test_local_rehearsal_resolves_test_database_without_mutating_source():
    values = {"DATABASE_URL": "mysql+pymysql://local@127.0.0.1:28779/jobagent"}
    target = migration_test_target(values, {})
    assert target.database == "jobagent_test" and target.port == 28779
    assert values["DATABASE_URL"].endswith("/jobagent")


def test_ci_rehearsal_uses_explicit_local_test_database():
    target = migration_test_target(
        {},
        {
            "APP_ENV": "testing",
            "TEST_DATABASE_URL": "mysql+pymysql://ci@127.0.0.1:3306/jobagent_test",
        },
    )
    assert target.database == "jobagent_test" and target.port == 3306


@pytest.mark.parametrize(
    "url",
    [
        "mysql+pymysql://ci@127.0.0.1:3306/jobagent",
        "mysql+pymysql://ci@127.0.0.1:3306/customer_test",
        "mysql+pymysql://ci@remote.example:3306/jobagent_test",
        "sqlite:///.runtime/dev.db",
    ],
)
def test_ci_rehearsal_refuses_live_remote_or_unrelated_databases(url):
    with pytest.raises(SystemExit):
        migration_test_target({}, {"APP_ENV": "testing", "TEST_DATABASE_URL": url})


def test_non_testing_environment_cannot_override_the_guard_with_test_url():
    with pytest.raises(SystemExit):
        migration_test_target(
            {"DATABASE_URL": "mysql+pymysql://local@localhost:3306/live"},
            {
                "APP_ENV": "production",
                "TEST_DATABASE_URL": "mysql+pymysql://ci@127.0.0.1:3306/jobagent_test",
            },
        )
