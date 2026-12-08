import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.company_intelligence.models import CompanyResearchProfile, ResearchFact
from app.database import Base, get_db
from app.main import app
from app.models import Contact, Lead


@pytest.fixture
def scoring_env(tmp_path):
    db_file = tmp_path / "scoring_test.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    with TestingSession() as session:
        lead = Lead(
            id="lead-score-1",
            organization_id="org-default",
            company_name="Apex Precision Robotics",
            company_key="apex-precision-robotics",
            domain="apexrobotics.in",
            industry="Industrial Automation & Robotics",
            location="Bengaluru, Karnataka",
            email="info@apexrobotics.in",
            phone="+918023456789",
            revenue="150 Crore",
            remarks="Expanding assembly plant; seeking automated pick-and-place solutions.",
            score=50,
        )
        contact = Contact(
            id="cnt-score-1",
            organization_id="org-default",
            lead_id="lead-score-1",
            name="Anand Kulkarni",
            title="VP of Manufacturing Technology",
            email="anand@apexrobotics.in",
            is_key_decision_maker=True,
        )
        profile = CompanyResearchProfile(
            id="prof-score-1",
            organization_id="org-default",
            lead_id="lead-score-1",
            company_name="Apex Precision Robotics",
            domain="apexrobotics.in",
        )
        fact1 = ResearchFact(
            id="f-1",
            company_id=profile.id,
            job_id="job-1",
            category="signals",
            field_name="Expansion Plans",
            value="Approved ₹50M capex for second manufacturing unit in Hosur.",
            extraction_agent="signals_agent",
            verification_status="verified",
        )
        fact2 = ResearchFact(
            id="f-2",
            company_id=profile.id,
            job_id="job-1",
            category="hiring_expansion",
            field_name="Hiring Growth",
            value="Actively recruiting 40 automation engineers.",
            extraction_agent="signals_agent",
            verification_status="verified",
        )
        session.add_all([lead, contact, profile, fact1, fact2])
        session.commit()

    def override_get_db():
        with TestingSession() as s:
            yield s

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)
    yield client, "lead-score-1"
    app.dependency_overrides.clear()


def test_transparent_opportunity_scoring_and_why_this_company(scoring_env):
    client, lead_id = scoring_env

    # 1. Test Opportunity Score Endpoint
    resp = client.get(f"/intelligence/leads/{lead_id}/opportunity-score")
    assert resp.status_code == 200
    data = resp.json()

    assert data["lead_id"] == lead_id
    assert data["company_name"] == "Apex Precision Robotics"
    assert "formula" in data
    assert data["formula"] == "S = w_f*F + w_i*I + w_e*E + w_r*R"
    assert "components" in data
    comp = data["components"]
    assert comp["fit_score"] >= 80  # Target industry + revenue + domain
    assert comp["intent_score"] >= 50  # Signals + remarks
    assert comp["engagement_score"] >= 40  # Key decision maker mapped
    assert data["overall_score"] >= 60

    # 2. Test "Why this company?" panel endpoint
    panel_resp = client.get(f"/intelligence/leads/{lead_id}/why-this-company")
    assert panel_resp.status_code == 200
    panel = panel_resp.json()
    assert len(panel["why_this_company"]) >= 1
    assert any("tier-1" in r.lower() or "industry" in r.lower() for r in panel["why_this_company"])
    assert len(panel["buying_signals"]) >= 1
    assert "recommended_action" in panel
