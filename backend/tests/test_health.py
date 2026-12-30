import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.session import engine, get_db
from app.main import app

pytestmark = pytest.mark.integration


def test_root_returns_application_info(client):
    response = client.get("/")
    assert response.status_code == 200
    assert response.json()["application"] == "ClauseGuard AI"


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "healthy", "application": "ClauseGuard AI"}


def test_cors_allows_configured_origin_only(client):
    allowed = get_settings().cors_origin_list[0]
    response = client.get("/health", headers={"Origin": allowed})
    assert response.headers["access-control-allow-origin"] == allowed

    response = client.get("/health", headers={"Origin": "http://evil.example"})
    assert "access-control-allow-origin" not in response.headers


def test_database_health_returns_503_when_unreachable(client):
    # Port 1 has no listener, so this is a genuine connection failure.
    dead_engine = create_engine(
        "postgresql+psycopg://nobody:not-a-secret@127.0.0.1:1/none",
        connect_args={"connect_timeout": 2},
    )

    def dead_db():
        with Session(dead_engine) as session:
            yield session

    app.dependency_overrides[get_db] = dead_db
    response = client.get("/health/db")
    assert response.status_code == 503
    assert response.json()["connection"] == "disconnected"
    assert "not-a-secret" not in response.text


def test_database_health_against_real_database(client):
    response = client.get("/health/db")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "healthy"
    assert body["database"] == engine.url.database
    assert body["pgvector"]["available"] is True
