import os
import secrets
from pathlib import Path

import pytest
from cryptography.fernet import Fernet

ROOT = Path(__file__).resolve().parents[1]
TEST_UPLOADS = ROOT / f".runtime/tests/uploads-{os.getpid()}"
TEST_UPLOADS.mkdir(parents=True, exist_ok=True)
os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL", "sqlite:///" + (ROOT / f".runtime/tests/test-{os.getpid()}.db").as_posix()
)
os.environ["JWT_SECRET"] = secrets.token_urlsafe(48)
os.environ["ENCRYPTION_KEY"] = Fernet.generate_key().decode()
os.environ["STORAGE_PATH"] = str(TEST_UPLOADS)
os.environ["APP_ENV"] = "testing"
# Rate-limit state is isolated from developer/CI Redis databases and reset per
# test. Individual cases still exercise the real limiter and its 429 response.
os.environ["RATE_LIMIT_STORAGE_URI"] = "memory://"

from fastapi.testclient import TestClient  # noqa: E402

from backend.api_gateway import limiter  # noqa: E402
from backend.db import Base, SessionLocal, engine  # noqa: E402
from backend.main import app  # noqa: E402


def validate_test_database(url):
    """Never let schema-reset fixtures erase a developer's configured database."""
    if url.get_backend_name() == "sqlite":
        name = url.database or ""
        if name in {"", ":memory:"} or (
            name.startswith("file:")
            and url.query.get("mode") == "memory"
            and url.query.get("uri", "").lower() in {"true", "1"}
        ):
            return
        test_root = (ROOT / ".runtime/tests").resolve()
        target = Path(name).resolve()
        if not target.is_relative_to(test_root):
            raise RuntimeError("Refusing schema-reset tests outside .runtime/tests; use an isolated test database")
    elif not (url.database or "").endswith("_test"):
        raise RuntimeError("Refusing schema-reset tests against a database without the _test suffix")


validate_test_database(engine.url)


@pytest.fixture(autouse=True)
def database():
    limiter._storage.reset()
    # SQLite cannot reliably drop a partially-created schema while foreign-key
    # enforcement is enabled (for example, after an interrupted HR migration).
    # Disable constraints only for this isolated test-schema reset, then restore
    # them before application code runs.
    if engine.dialect.name == "sqlite":
        with engine.begin() as connection:
            connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
            existing_tables = (
                connection.exec_driver_sql(
                    "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
                )
                .scalars()
                .all()
            )
            for table_name in existing_tables:
                connection.exec_driver_sql(f'DROP TABLE IF EXISTS "{table_name.replace(chr(34), chr(34) * 2)}"')
            Base.metadata.create_all(connection)
            connection.exec_driver_sql("PRAGMA foreign_keys=ON")
    else:
        # MySQL cannot topologically sort the intentional organizations/users
        # ownership cycle during DROP. This fixture is already guarded to an
        # isolated *_test database, so disable FK checks and drop only the
        # application tables explicitly before recreating the schema.
        with engine.begin() as connection:
            connection.exec_driver_sql("SET FOREIGN_KEY_CHECKS=0")
            for table in reversed(list(Base.metadata.tables.values())):
                connection.exec_driver_sql(f"DROP TABLE IF EXISTS `{table.name.replace('`', '``')}`")
            connection.exec_driver_sql("SET FOREIGN_KEY_CHECKS=1")
            Base.metadata.create_all(connection)
    yield


@pytest.fixture
def client():
    with TestClient(app) as client:
        yield client


def register(client, email="candidate@example.com"):
    response = client.post(
        "/api/auth/register", json={"email": email, "name": "Riya Shah", "password": "Test-password-31415!"}
    )
    assert response.status_code == 201, response.text
    client.headers["X-CSRF-Token"] = response.json()["csrf"]
    return response.json()["user"]


@pytest.fixture
def user(client):
    return register(client)


@pytest.fixture
def db():
    with SessionLocal() as session:
        yield session


@pytest.fixture
def role(client, user):
    response = client.post(
        "/api/roles",
        json={
            "name": "Python Developer",
            "config": {
                "keywords": ["Python", "FastAPI"],
                "required_skills": ["Python", "FastAPI"],
                "minimum_match": 50,
            },
        },
    )
    assert response.status_code == 201
    return response.json()


@pytest.fixture
def job_payload(client, user):
    source = next(row for row in client.get("/api/sources").json() if row["adapter"] == "manual")
    return {
        "title": "Python Backend Engineer",
        "company": "Example Labs",
        "location": "Bangalore",
        "description": "Build Python APIs with FastAPI, SQL and Docker. 3 years of experience required.",
        "url": "https://example.com/jobs/engineer",
        "source_id": source["id"],
        "external_id": "job-1",
        "skills": ["Python", "FastAPI", "Docker"],
        "experience_min": 3,
        "work_mode": "Hybrid",
    }
