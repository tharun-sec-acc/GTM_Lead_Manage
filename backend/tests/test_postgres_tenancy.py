"""Opt-in test against the disposable migrated audit database."""
import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import Session

from app.main import app  # noqa: F401 - register all ORM relationships when run standalone
from app.auth.models import Organization
from app.events.models import CustomerEvent
from app.tenancy import bind_tenant


def test_customer_event_policy_and_pool_reuse():
    url = os.getenv("TEST_RLS_DATABASE_URL")
    if not url:
        pytest.skip("Requires a disposable PostgreSQL database with customer_events_rls.sql applied")
    engine = create_engine(url, pool_size=1, max_overflow=0)
    role = "ip_test_" + uuid4().hex
    ids = [str(uuid4()) for _ in range(2)]
    try:
        with Session(engine) as admin:
            admin.execute(text(f"CREATE ROLE {role} NOLOGIN NOSUPERUSER NOBYPASSRLS"))
            admin.execute(text(f"GRANT SELECT, INSERT, UPDATE ON customer_events TO {role}"))
            for org in ids:
                admin.add(Organization(id=org, slug=org, name="RLS test"))
            admin.flush()
            for org in ids:
                admin.add(CustomerEvent(organization_id=org, event_name="test"))
            admin.commit()
        for org, other in (ids, ids[::-1]):
            with Session(engine) as db:
                db.execute(text(f"SET LOCAL ROLE {role}"))
                assert db.scalar(text("SELECT count(*) FROM customer_events")) == 0
                bind_tenant(db, org)
                assert db.scalars(text("SELECT organization_id FROM customer_events")).all() == [org]
                with pytest.raises(ValueError):
                    bind_tenant(db, other)
                db.commit()
                db.execute(text(f"SET LOCAL ROLE {role}"))
                assert db.scalar(text("SELECT count(*) FROM customer_events")) == 1
                with pytest.raises(ProgrammingError) as denied:
                    db.execute(text("UPDATE customer_events SET organization_id=:org"), {"org": other})
                assert denied.value.orig.sqlstate == "42501"
                db.rollback()
                db.execute(text(f"SET LOCAL ROLE {role}"))
                with pytest.raises(ProgrammingError) as denied:
                    db.add(CustomerEvent(organization_id=other, event_name="denied"))
                    db.flush()
                assert denied.value.orig.sqlstate == "42501"
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM organizations WHERE id IN (:a,:b)"), dict(zip(("a", "b"), ids)))
            conn.execute(text(f"REVOKE SELECT, INSERT, UPDATE ON customer_events FROM {role}"))
            conn.execute(text(f"DROP ROLE {role}"))
        engine.dispose()
