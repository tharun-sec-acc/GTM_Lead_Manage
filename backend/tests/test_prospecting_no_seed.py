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


def test_gleif_search_returns_registry_entities(monkeypatch, client):
    """GLEIF adapter returns real registry fields and never fabricates contacts."""
    import httpx
    from app.prospecting import service as prospecting_service

    payload = {
        "data": [
            {
                "id": "5493001KJTIIGC8Y1R12",
                "attributes": {
                    "entity": {
                        "legalName": {"name": "ACME MANUFACTURING LTD"},
                        "jurisdiction": "GB",
                        "status": "ACTIVE",
                        "legalAddress": {
                            "addressLines": ["1 Test Street"],
                            "city": "London",
                            "country": "GB",
                        },
                        "headquartersAddress": {
                            "addressLines": ["1 Test Street"],
                            "city": "London",
                            "country": "GB",
                        },
                        "otherNames": [{"name": "ACME MFG"}],
                    },
                    "registration": {
                        "status": "ISSUED",
                        "initialRegistrationDate": "2012-03-01T00:00:00Z",
                    },
                },
            }
        ]
    }

    def handler(request):
        assert request.url.path.endswith("/lei-records")
        return httpx.Response(200, json=payload)

    real_client = httpx.Client
    monkeypatch.setattr(
        prospecting_service.httpx,
        "Client",
        lambda *a, **k: real_client(transport=httpx.MockTransport(handler), timeout=5),
    )

    response = client.post(
        "/api/prospecting/gleif/search",
        json={"query": "ACME", "jurisdiction": "gb", "limit": 5},
    )

    assert response.status_code == 200, response.text
    rows = response.json()
    assert len(rows) == 1
    row = rows[0]
    assert row["lei"] == "5493001KJTIIGC8Y1R12"
    assert row["legal_name"] == "ACME MANUFACTURING LTD"
    assert row["jurisdiction"] == "GB"
    assert row["entity_status"] == "ACTIVE"
    assert row["source"] == "gleif"
    # No fabricated contact fields exist on the schema at all.
    assert "email" not in row and "phone" not in row


def test_gleif_search_provider_failure_is_explicit(monkeypatch, client):
    import httpx
    from app.prospecting import service as prospecting_service

    def handler(request):
        return httpx.Response(503)

    real_client = httpx.Client
    monkeypatch.setattr(
        prospecting_service.httpx,
        "Client",
        lambda *a, **k: real_client(transport=httpx.MockTransport(handler), timeout=5),
    )

    response = client.post("/api/prospecting/gleif/search", json={"query": "ACME"})
    assert response.status_code == 400
    assert "gleif" in response.json()["detail"].lower()


def test_edgar_search_returns_registrants(monkeypatch, client):
    """SEC EDGAR adapter hydrates FTS hits via the submissions API."""
    import httpx
    from app.prospecting import service as prospecting_service

    fts_payload = {
        "hits": {
            "hits": [
                {"_source": {"ciks": ["320193"], "display_names": ["APPLE INC  (AAPL)  (CIK 0000320193)"]}},
                {"_source": {"ciks": ["320193"], "display_names": ["APPLE INC  (AAPL)  (CIK 0000320193)"]}},
                {"_source": {"ciks": [999999], "display_names": ["OTHER CORP  (CIK 0000999999)"]}},
            ]
        }
    }
    submissions = {
        "0000320193": {
            "cik": "320193",
            "name": "Apple Inc.",
            "tickers": ["AAPL"],
            "exchanges": ["Nasdaq"],
            "sic": "3571",
            "sicDescription": "Electronic Computers",
            "stateOfIncorporation": "CA",
            "fiscalYearEnd": "0926",
            "entityType": "operating",
            "formerNames": [{"name": "Apple Computer, Inc."}],
        },
        "0000999999": {"cik": "999999", "name": "Other Corp", "tickers": [], "exchanges": []},
    }

    def handler(request):
        if "search-index" in request.url.path:
            return httpx.Response(200, json=fts_payload)
        if "/submissions/" in request.url.path:
            cik = request.url.path.rsplit("CIK", 1)[-1].replace(".json", "")
            return httpx.Response(200, json=submissions.get(cik[-10:], {}))
        return httpx.Response(404)

    real_client = httpx.Client
    monkeypatch.setattr(
        prospecting_service.httpx,
        "Client",
        lambda *a, **k: real_client(transport=httpx.MockTransport(handler), timeout=5),
    )

    response = client.post("/api/prospecting/edgar/search", json={"query": "apple", "limit": 5})
    assert response.status_code == 200, response.text
    rows = response.json()
    assert len(rows) == 2
    apple = rows[0]
    assert apple["name"] == "Apple Inc."
    assert apple["cik"] == "320193"
    assert apple["tickers"] == ["AAPL"]
    assert apple["sic_description"] == "Electronic Computers"
    assert apple["former_names"] == ["Apple Computer, Inc."]
    assert apple["source"] == "sec_edgar"
    assert "email" not in apple and "phone" not in apple


def test_edgar_search_provider_failure_is_explicit(monkeypatch, client):
    import httpx
    from app.prospecting import service as prospecting_service

    def handler(request):
        return httpx.Response(503)

    real_client = httpx.Client
    monkeypatch.setattr(
        prospecting_service.httpx,
        "Client",
        lambda *a, **k: real_client(transport=httpx.MockTransport(handler), timeout=5),
    )

    response = client.post("/api/prospecting/edgar/search", json={"query": "ACME"})
    assert response.status_code == 400
    assert "edgar" in response.json()["detail"].lower()
