"""Prospecting must never fall back to fabricated leads."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.database import Base, get_db
from app.main import app


@pytest.fixture
def client(tmp_path):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'prospecting.db'}", connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def override_db():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    engine.dispose()


def test_apollo_without_key_returns_configuration_error(monkeypatch, client):
    monkeypatch.setattr(settings, "apollo_api_key", "")

    response = client.post("/api/prospecting/apollo/search", json={"company_name": "VRL Logistics"})

    assert response.status_code == 400
    assert "not connected" in response.json()["detail"].lower()
    assert not isinstance(response.json(), list)


def test_maps_without_key_returns_configuration_error(monkeypatch, client):
    monkeypatch.delenv("GOOGLE_MAPS_API_KEY", raising=False)

    response = client.post(
        "/api/prospecting/maps/search",
        json={"query": "Logistics", "location": "Hubballi, Karnataka"},
    )

    assert response.status_code == 400
    assert "not connected" in response.json()["detail"].lower()


@pytest.mark.parametrize(
    "path",
    ["/api/prospecting/tracxn/search", "/api/prospecting/clay/waterfall", "/api/prospecting/osint/lookup"],
)
def test_demo_only_provider_endpoints_are_gone(client, path):
    response = client.post(path, json={})

    assert response.status_code in (404, 405)
