import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.auth.dependencies import get_tenant_context, TenantContext, require_role
from app.auth.models import Organization, OrganizationMember, User
from app.database import Base, get_db
from app.main import app


@pytest.fixture
def templates_env(tmp_path):
    db_file = tmp_path / "templates_test.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, expire_on_commit=False, bind=engine)

    with TestingSession() as session:
        org = Organization(id="org-tmpl-1", name="OmniTech Systems", slug="omnitech")
        user = User(
            id="usr-tmpl-1",
            email="admin@omnitech.com",
            hashed_password="hash",
            full_name="Admin User",
            is_active=True,
        )
        member = OrganizationMember(
            id="mem-tmpl-1",
            organization_id=org.id,
            user_id=user.id,
            role="admin",
        )
        session.add_all([org, user, member])
        session.commit()

    def override_get_db():
        with TestingSession() as s:
            yield s

    def override_tenant():
        return TenantContext(
            user=user,
            organization=org,
            member=member,
        )

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_tenant_context] = override_tenant
    app.dependency_overrides[require_role("admin")] = override_tenant

    client = TestClient(app)
    yield client, "org-tmpl-1"
    app.dependency_overrides.clear()


def test_industry_templates_catalog_and_application(templates_env):
    client, org_id = templates_env

    # 1. Retrieve Template Catalog
    cat_resp = client.get("/crm/templates")
    assert cat_resp.status_code == 200
    templates = cat_resp.json()
    assert len(templates) >= 5
    ids = [t["id"] for t in templates]
    assert "manufacturing" in ids
    assert "it_services" in ids
    assert "logistics" in ids
    assert "real_estate" in ids
    assert "healthcare" in ids

    # 2. Apply Manufacturing Template
    apply_resp = client.post("/crm/templates/apply", json={"template_id": "manufacturing"})
    assert apply_resp.status_code == 200
    applied = apply_resp.json()
    assert applied["success"] is True
    assert applied["template_id"] == "manufacturing"
    stages = applied["stages_configured"]
    assert "New Technical Inquiry" in stages
    assert "GST Quotation Submitted" in stages
    assert "Purchase Order Received" in stages
    assert len(applied["custom_fields_suggested"]) >= 3
