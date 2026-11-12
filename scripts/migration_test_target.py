"""Resolve only the isolated MySQL database allowed for migration rehearsals."""

from sqlalchemy.engine import make_url


def migration_test_target(values, environment):
    explicit_test_url = environment.get("TEST_DATABASE_URL")
    if environment.get("APP_ENV") == "testing" and explicit_test_url:
        target = make_url(explicit_test_url)
        if (
            target.get_backend_name() != "mysql"
            or target.host not in {"127.0.0.1", "localhost", "::1"}
            or target.database != "jobagent_test"
        ):
            raise SystemExit("Migration reset requires the explicitly configured local jobagent_test database")
        return target
    source = make_url(values["DATABASE_URL"])
    if (
        source.host != "127.0.0.1"
        or source.port != 28779
        or source.database != "jobagent"
        or source.get_backend_name() != "mysql"
    ):
        raise SystemExit("Migration reset is restricted to this workspace's local MySQL test database")
    return source.set(database="jobagent_test")
