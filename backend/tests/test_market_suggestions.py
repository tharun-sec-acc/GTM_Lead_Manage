import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.auth.models import Organization, OrganizationMember, User
from app.auth.security import create_access_token
from app.company_intelligence.sources import website
from app.database import Base, get_db
from app.main import app
from app.market_suggestions import service
from app.market_suggestions.models import MarketSuggestionRun
from app.models import Lead, Product, ProductLead


def test_source_extraction_prefers_article_text_over_navigation(monkeypatch):
    url = "https://en.wikipedia.org/wiki/Example"
    html = b"""<title>Example</title><nav>Global menu</nav><main><nav>Page tools</nav>
        <div id="mw-content-text"><div><p><b>Example</b>, a rental operator, has offices in Delhi.</p></div>
        <p>Another article paragraph.</p></div><p>Page footer</p></main>"""
    monkeypatch.setattr(website, "_pinned_request", lambda *args, **kwargs: website._Response(
        url=url, status=200, headers={"content-type": "text/html"}, body=html,
    ))
    page = website.fetch_public_page(url, 300_000, prefer_main=True)
    assert page.text == "Example, a rental operator, has offices in Delhi. Another article paragraph."


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'suggestions.sqlite'}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    with factory.begin() as session:
        for suffix in ("a", "b"):
            session.add_all([
                Organization(id=f"org-{suffix}", name=f"Workspace {suffix}", slug=f"workspace-{suffix}"),
                User(id=f"user-{suffix}", email=f"user-{suffix}@example.com", full_name=f"Owner {suffix}",
                     hashed_password="unused"),
                OrganizationMember(organization_id=f"org-{suffix}", user_id=f"user-{suffix}", role="owner"),
                Product(id=f"product-{suffix}", organization_id=f"org-{suffix}", slug=f"product-{suffix}",
                        name=f"Inspection software {suffix}", description="Photo-based vehicle intake and handover."),
            ])

    def get_test_db():
        with factory() as session:
            yield session

    monkeypatch.setattr(service, "SessionLocal", factory)
    monkeypatch.setattr(service.settings, "market_suggestions_verify_registry", False)
    monkeypatch.setitem(app.dependency_overrides, get_db, get_test_db)
    headers = {
        key: {"Authorization": f"Bearer {create_access_token(f'user-{key}', f'org-{key}', 'owner')[0]}"}
        for key in ("a", "b")
    }
    yield TestClient(app), factory, headers
    engine.dispose()


def test_discovery_review_and_tenant_scoped_crm_handoff(workspace, monkeypatch):
    client, factory, headers = workspace
    url = "/api/products/product-a/market-suggestions"
    response = client.post(url, json={"geography": "India"}, headers=headers["a"])
    assert response.status_code == 202
    run_id = response.json()["id"]

    def infer(_, schema, prompt, data, **kwargs):
        if schema is service.Plan:
            assert data["product"] == "Inspection software a"
            assert "Photo-based" in data["material"]
            return service.Plan(
                product_understanding="Photo inspection at vehicle handover.",
                market_unit="operating companies",
                segments=[service.Segment(
                    name="Rental firms", use_case="Document condition at pickup.",
                    buyer_roles=["Fleet manager"], markets_to_explore=["Airport rental"],
                    trigger_to_watch="Fleet expansion", what_to_validate="Handover volume",
                    search_terms="car rental companies",
                )],
            )
        return service.Findings(
            observations=[
                service.Observation(source_number=1, name="Example Rentals", kind="company",
                    why_relevant="Investigate photo workflows at handover.",
                    quote="Example Rentals operates a rental fleet in Delhi.", location="Delhi"),
                service.Observation(source_number=1, name="Invented Rentals", kind="company",
                    why_relevant="An unsubstantiated company.",
                    quote="Invented Rentals operates a rental fleet."),
            ],
            published_counts=[service.PublishedCount(
                source_number=1, count=1200, unit="rental firms", geography="India", period="2025",
                quote="India had 1,200 rental firms in 2025.",
            )],
        )

    monkeypatch.setattr(service, "infer", infer)
    monkeypatch.setattr(service, "gather", lambda terms, geography: ([{
        "url": "https://example.com/rentals", "title": "Rental directory",
        "text": "Example Rentals operates a rental fleet in Delhi. India had 1,200 rental firms in 2025.",
        "retrieved_at": "2026-12-07T00:00:00Z",
    }], []))
    service.process_run(run_id)
    run = client.get(f"{url}/{run_id}", headers=headers["a"]).json()
    assert run["status"] == "completed"
    assert [item["name"] for item in run["results"]["0"]["suggestions"]] == ["Example Rentals"]
    assert run["results"]["0"]["published_counts"][0]["count"] == 1200
    assert "score" not in run["results"]["0"]["suggestions"][0]
    assert client.get(f"{url}/{run_id}", headers=headers["b"]).status_code == 404
    assert client.get(f"/api/products/product-b/market-suggestions/{run_id}", headers=headers["b"]).status_code == 404

    suggestion_id = run["results"]["0"]["suggestions"][0]["id"]
    save_url = f"{url}/{run_id}/companies/{suggestion_id}/save"
    assert client.post(save_url, headers=headers["b"]).status_code == 404
    first = client.post(save_url, headers=headers["a"])
    second = client.post(save_url, headers=headers["a"])
    assert first.status_code == second.status_code == 200
    assert first.json()["lead_id"] == second.json()["lead_id"]
    with factory() as session:
        saved = session.scalar(select(Lead))
        assert saved.organization_id == "org-a" and saved.email is None
        assert saved.extra["market_suggestions"][0]["buyer_roles"] == ["Fleet manager"]
        assert session.scalar(select(ProductLead)).product_id == "product-a"


def test_resume_uses_checkpoints_and_cancel_keeps_them(workspace, monkeypatch):
    client, factory, headers = workspace
    url = "/api/products/product-a/market-suggestions"
    run_id = client.post(url, json={}, headers=headers["a"]).json()["id"]
    with factory.begin() as session:
        run = session.get(MarketSuggestionRun, run_id)
        run.plan = {"segments": [
            {"name": "Checked", "use_case": "First", "search_terms": "checked"},
            {"name": "Pending", "use_case": "Second", "search_terms": "pending"},
        ]}
        run.results = {"0": {"suggestions": [], "sources_read": 2}}
        run.status = "partial"
    visits = []
    monkeypatch.setattr(service, "gather", lambda terms, geography: (visits.append(terms) or [], []))
    assert client.patch(f"{url}/{run_id}", json={"action": "resume"}, headers=headers["a"]).status_code == 200
    assert client.patch(f"{url}/{run_id}", json={"action": "cancel"}, headers=headers["a"]).status_code == 200
    service.process_run(run_id)
    assert not visits
    assert client.patch(f"{url}/{run_id}", json={"action": "resume"}, headers=headers["a"]).status_code == 200
    service.process_run(run_id)
    assert visits == ["pending"]
    assert client.get(f"{url}/{run_id}", headers=headers["a"]).json()["results"]["0"]["sources_read"] == 2
