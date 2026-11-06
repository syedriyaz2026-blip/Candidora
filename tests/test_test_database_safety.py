import pytest
from sqlalchemy.engine import make_url

from tests.conftest import ROOT, validate_test_database


@pytest.mark.parametrize(
    "database",
    [
        "sqlite:///.runtime/dev.db",
        "sqlite:///production.db",
        "sqlite:///.runtime/tests/../../live.db",
        "mysql+pymysql://localhost/jobagent",
    ],
)
def test_schema_reset_refuses_non_test_databases(database):
    with pytest.raises(RuntimeError, match="Refusing schema-reset"):
        validate_test_database(make_url(database))


@pytest.mark.parametrize(
    "database",
    [
        "sqlite:///:memory:",
        "sqlite:///file:candidora-test?mode=memory&cache=shared&uri=true",
        "sqlite:///" + (ROOT / ".runtime/tests/safety-check.db").as_posix(),
        "mysql+pymysql://localhost/jobagent_test",
    ],
)
def test_schema_reset_accepts_isolated_test_databases(database):
    validate_test_database(make_url(database))
