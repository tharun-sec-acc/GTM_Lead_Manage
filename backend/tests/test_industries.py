"""Industry edition catalog, application and configuration tests."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.crm.models import Pipeline, PipelineStage
from app.database import Base, get_db
from app.industries.models import IndustryEditionConfig
from app.main import app
from app.models import Organization


@pytest.fixture
def test_db():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    def override_get_db():
        session = TestingSession()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    yield TestingSession
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def client(test_db):
    return TestClient(app)


def register(client, email: str, organization_name: str) -> dict:
    res = client.post(
        "/auth/register",
        json={
            "email": email,
            "password": "Password12345!",
            "full_name": email.split("@")[0].title(),
            "organization_name": organization_name,
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def add_read_only_member(client, owner: dict, email: str) -> dict:
    invite = client.post(
        "/organizations/members/invite",
        headers=auth(owner["access_token"]),
        json={"email": email, "role": "read_only"},
    )
    assert invite.status_code == 201, invite.text
    token = invite.json()["invite_url"].split("/invite/")[-1]
    accept = client.post(
        "/public/invitations/accept",
        json={"token": token, "full_name": "Viewer", "password": "ViewerPassword123!"},
    )
    assert accept.status_code in (200, 201), accept.text
    login = client.post(
        "/auth/login", json={"email": email, "password": "ViewerPassword123!"}
    )
    assert login.status_code == 200, login.text
    return login.json()


def test_industry_catalog_lists_editions_with_business_details(client):
    owner = register(client, "ind-cat@alpha.com", "Ind Alpha")
    res = client.get("/industries/editions", headers=auth(owner["access_token"]))
    assert res.status_code == 200
    editions = {row["key"]: row for row in res.json()}
    expected = {
        "manufacturing",
        "it_saas",
        "real_estate",
        "professional_services",
        "logistics",
        "distribution",
        "healthcare_services",
    }
    assert expected <= set(editions)
    logistics = editions["logistics"]
    assert logistics["lifecycle"]
    assert logistics["typical_entities"]
    assert logistics["data_requirements"]
    assert logistics["commercial_workflows"]
    assert "DHL Developer Portal" in logistics["external_systems"]
    assert logistics["applied"] is False

    single = client.get("/industries/editions/logistics", headers=auth(owner["access_token"]))
    assert single.status_code == 200
    assert single.json()["key"] == "logistics"
    missing = client.get("/industries/editions/unknown-industry", headers=auth(owner["access_token"]))
    assert missing.status_code == 404


def test_apply_industry_edition_creates_config_and_pipeline(client, test_db):
    owner = register(client, "ind-apply@alpha.com", "Ind Apply")
    viewer = add_read_only_member(client, owner, "ind-viewer@alpha.com")
    org_id = owner["organization"]["id"]

    forbidden = client.post(
        "/industries/editions/manufacturing/apply",
        headers=auth(viewer["access_token"]),
    )
    assert forbidden.status_code == 403

    applied = client.post(
        "/industries/editions/manufacturing/apply",
        headers=auth(owner["access_token"]),
    )
    assert applied.status_code == 201, applied.text
    body = applied.json()
    config = body["config"]
    assert config["edition_key"] == "manufacturing"
    assert config["is_active"] is True
    assert config["terminology"]["opportunity"] == "Indent / Order"
    assert len(config["pipeline_stages"]) == 7
    assert body["pipeline"]["name"] == "Manufacturing Pipeline"
    assert body["pipeline"]["stages_created"] == 7

    with test_db() as session:
        pipeline = session.get(Pipeline, body["pipeline"]["id"])
        assert pipeline is not None
        assert pipeline.organization_id == org_id
        stages = session.scalars(
            select(PipelineStage).where(PipelineStage.pipeline_id == pipeline.id)
        ).all()
        assert len(stages) == 7
        assert [s.name for s in stages][0] == "Lead"
        assert any(s.is_won for s in stages)
        org = session.get(Organization, org_id)
        assert org.settings["industry_edition"] == "manufacturing"

    current = client.get("/industries/config", headers=auth(owner["access_token"]))
    assert current.status_code == 200
    assert current.json()["active"] is True
    assert current.json()["edition_key"] == "manufacturing"

    listing = client.get("/industries/editions", headers=auth(owner["access_token"])).json()
    by_key = {row["key"]: row for row in listing}
    assert by_key["manufacturing"]["applied"] is True
    assert by_key["logistics"]["applied"] is False


def test_switching_patch_and_reset_industry_edition(client, test_db):
    owner = register(client, "ind-switch@alpha.com", "Ind Switch")
    org_id = owner["organization"]["id"]

    first = client.post(
        "/industries/editions/it_saas/apply", headers=auth(owner["access_token"])
    )
    assert first.status_code == 201, first.text
    first_pipeline_id = first.json()["pipeline"]["id"]

    second = client.post(
        "/industries/editions/logistics/apply", headers=auth(owner["access_token"])
    )
    assert second.status_code == 201, second.text
    assert second.json()["config"]["edition_key"] == "logistics"

    with test_db() as session:
        configs = session.scalars(
            select(IndustryEditionConfig).where(IndustryEditionConfig.organization_id == org_id)
        ).all()
        active = [c for c in configs if c.is_active]
        assert len(active) == 1
        assert active[0].edition_key == "logistics"
        pipelines = session.scalars(
            select(Pipeline).where(Pipeline.organization_id == org_id)
        ).all()
        assert len(pipelines) == 2
        assert {str(p.id) for p in pipelines} == {first_pipeline_id, second.json()["pipeline"]["id"]}

    patched = client.patch(
        "/industries/config",
        headers=auth(owner["access_token"]),
        json={
            "terminology": {"account": "Shipper Account"},
            "qualification_fields": ["monthly_shipments", "lanes"],
        },
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["terminology"]["account"] == "Shipper Account"
    assert patched.json()["qualification_fields"] == ["monthly_shipments", "lanes"]

    reset = client.delete("/industries/config", headers=auth(owner["access_token"]))
    assert reset.status_code == 200
    assert reset.json()["reset"] is True
    after = client.get("/industries/config", headers=auth(owner["access_token"])).json()
    assert after["active"] is False
    assert after["edition_key"] is None

    no_config_patch = client.patch(
        "/industries/config",
        headers=auth(owner["access_token"]),
        json={"terminology": {"account": "Nope"}},
    )
    assert no_config_patch.status_code == 404


def test_industry_config_is_tenant_scoped(client):
    first = register(client, "ind-first@alpha.com", "Ind First")
    second = register(client, "ind-second@beta.com", "Ind Second")
    client.post("/industries/editions/professional_services/apply", headers=auth(first["access_token"]))

    second_config = client.get("/industries/config", headers=auth(second["access_token"]))
    assert second_config.status_code == 200
    assert second_config.json()["active"] is False
    second_editions = client.get("/industries/editions", headers=auth(second["access_token"])).json()
    assert all(row["applied"] is False for row in second_editions)
