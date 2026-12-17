from alembic import context
from sqlalchemy import engine_from_config, pool, text

from app.config import settings
from app.database import Base
from app import models  # noqa: F401
from app.company_intelligence import models as company_intelligence_models  # noqa: F401
from app.meetings import models as meeting_models  # noqa: F401
from app.auth import models as auth_models  # noqa: F401
from app.crm import models as crm_models  # noqa: F401
from app.advertising import models as advertising_models  # noqa: F401
from app.conversations import models as conversations_models  # noqa: F401
from app.automation import models as automation_models  # noqa: F401
from app.commerce import models as commerce_models  # noqa: F401
from app.customers import models as customer_models  # noqa: F401
from app.projects import models as project_models  # noqa: F401
from app.telephony import models as telephony_models  # noqa: F401
from app.events import models as events_models  # noqa: F401
from app.deliverability import models as deliverability_models  # noqa: F401
from app.agents import models as agents_models  # noqa: F401
from app.compliance import models as compliance_models  # noqa: F401
from app.connectors import models as connector_models  # noqa: F401
from app.signals import models as signal_models  # noqa: F401
from app.deal_rooms import models as deal_room_models  # noqa: F401
from app.renewals import models as renewal_models  # noqa: F401
from app.studio import models as studio_models  # noqa: F401

from app.market_suggestions import models as market_suggestion_models  # noqa: F401
from app.analytics import models as analytics_models  # noqa: F401
from app.admin import models as admin_models  # noqa: F401
from app.prospecting import models as prospecting_models  # noqa: F401
from app.landing import models as landing_models  # noqa: F401
from app.market_intelligence import models as market_intelligence_models  # noqa: F401
from app.developer import models as developer_models  # noqa: F401
from app.portals import models as portals_models  # noqa: F401
from app.industries import models as industry_models  # noqa: F401
from app.customer import models as customer_context_models  # noqa: F401
from app.linkedin import models as linkedin_models  # noqa: F401
from app.twilio import models as twilio_models  # noqa: F401
from app.meta import models as meta_models  # noqa: F401
from app.custom_fields import models as custom_fields_models  # noqa: F401
from app.notifications import models as notifications_models  # noqa: F401
from app.analytics import enhanced_models as analytics_enhanced_models  # noqa: F401
from app.events import domain_events as domain_events_models  # noqa: F401

config = context.config
config.set_main_option("sqlalchemy.url", settings.database_url.replace("%", "%%"))
target_metadata = Base.metadata

CREATE_VERSION_TABLE = (
    "CREATE TABLE IF NOT EXISTS alembic_version "
    "(version_num VARCHAR(128) NOT NULL PRIMARY KEY)"
)
WIDEN_VERSION_COLUMN = "ALTER TABLE alembic_version ALTER COLUMN version_num TYPE VARCHAR(128)"

if context.is_offline_mode():
    context.configure(url=settings.database_url, target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        if context.get_context().dialect.name == "postgresql":
            context.execute(CREATE_VERSION_TABLE)
            context.execute(WIDEN_VERSION_COLUMN)
        context.run_migrations()
else:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section), prefix="sqlalchemy.", poolclass=pool.NullPool
    )
    with connectable.connect() as connection:
        if connection.dialect.name == "postgresql":
            with connection.begin():
                connection.execute(text(CREATE_VERSION_TABLE))
                connection.execute(text(WIDEN_VERSION_COLUMN))
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()
        connection.commit()
