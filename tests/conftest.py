import os
import secrets
from pathlib import Path

import pytest
from cryptography.fernet import Fernet

ROOT = Path(__file__).resolve().parents[1]
(ROOT / ".runtime/tests/uploads").mkdir(parents=True, exist_ok=True)
os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL", "sqlite:///" + (ROOT / ".runtime/tests/test.db").as_posix()
)
os.environ["JWT_SECRET"] = secrets.token_urlsafe(48)
os.environ["ENCRYPTION_KEY"] = Fernet.generate_key().decode()
os.environ["STORAGE_PATH"] = str(ROOT / ".runtime/tests/uploads")
os.environ["APP_ENV"] = "testing"

from fastapi.testclient import TestClient  # noqa: E402

from backend.db import Base, SessionLocal, engine  # noqa: E402
from backend.main import app  # noqa: E402

if engine.dialect.name != "sqlite" and not (engine.url.database or "").endswith("_test"):
    raise RuntimeError("Refusing schema-reset tests against a database without the _test suffix")


@pytest.fixture(autouse=True)
def database():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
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
