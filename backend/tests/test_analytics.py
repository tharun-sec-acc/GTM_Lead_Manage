"""Tests for User Behavior Analytics module."""

import pytest
from datetime import datetime, timezone, timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.analytics.models import (
    ProductAnalyticsEvent,
    ProductAnalyticsSession,
    ProductAnalyticsDaily,
    ProductAnalyticsPreferences,
    ProductAnalyticsHeatmap,
    ProductAnalyticsFormAbandonment,
    ProductAnalyticsSessionReplay,
)
from app.analytics.service import (
    track_batch_events,
    update_session,
    aggregate_daily_stats,
    get_dashboard_overview,
    cleanup_old_events,
)
from app.analytics.cache import (
    get_cached_dashboard,
    set_cached_dashboard,
    invalidate_dashboard_cache,
)


@pytest.fixture
def db_session():
    """Create a test database session."""
    # Use in-memory SQLite for testing
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    yield session
    session.close()


class TestAnalyticsModels:
    """Test analytics model creation and constraints."""
    
    def test_product_analytics_event_creation(self, db_session):
        event = ProductAnalyticsEvent(
            event_id="test_event_123",
            session_id="session_123",
            event_name="page_view",
            page="/dashboard",
            component=None,
            metadata={"test": "data"},
        )
        db_session.add(event)
        db_session.commit()
        
        assert event.id is not None
        assert event.event_id == "test_event_123"
        assert event.event_name == "page_view"
        
        # Test idempotency constraint
        with pytest.raises(Exception):
            duplicate = ProductAnalyticsEvent(
                event_id="test_event_123",
                session_id="session_123",
                event_name="page_view",
            )
            db_session.add(duplicate)
            db_session.commit()
    
    def test_product_analytics_session_creation(self, db_session):
        session = ProductAnalyticsSession(
            id="session_123",
            device_type="desktop",
            browser="Chrome",
            operating_system="Windows",
            screen_width=1920,
            screen_height=1080,
            entry_page="/login",
            exit_page="/dashboard",
            is_returning=False,
            page_views=5,
            interactions=10,
            errors=0,
        )
        db_session.add(session)
        db_session.commit()
        
        assert session.id == "session_123"
        assert session.device_type == "desktop"
        assert session.page_views == 5
    
    def test_product_analytics_preferences_creation(self, db_session):
        prefs = ProductAnalyticsPreferences(
            user_id="user_123",
            analytics_enabled=True,
            replay_enabled=False,
        )
        db_session.add(prefs)
        db_session.commit()
        
        assert prefs.analytics_enabled is True
        assert prefs.replay_enabled is False


class TestAnalyticsService:
    """Test analytics service functions."""
    
    def test_track_batch_events(self, db_session):
        events_data = [
            {
                "event_id": "event_1",
                "event_name": "page_view",
                "page": "/dashboard",
                "session_id": "session_123",
            },
            {
                "event_id": "event_2",
                "event_name": "button_clicked",
                "page": "/dashboard",
                "component": "create_lead",
                "session_id": "session_123",
            },
        ]
        
        tracked = track_batch_events(db_session, events_data)
        db_session.commit()
        
        assert len(tracked) == 2
        assert tracked[0].event_name == "page_view"
        assert tracked[1].event_name == "button_clicked"
    
    def test_track_batch_events_idempotency(self, db_session):
        events_data = [
            {
                "event_id": "event_1",
                "event_name": "page_view",
                "page": "/dashboard",
                "session_id": "session_123",
            },
        ]
        
        # Track first time
        tracked1 = track_batch_events(db_session, events_data)
        db_session.commit()
        assert len(tracked1) == 1
        
        # Track again (should be skipped)
        tracked2 = track_batch_events(db_session, events_data)
        db_session.commit()
        assert len(tracked2) == 0
    
    def test_update_session(self, db_session):
        session_data = {
            "device_type": "mobile",
            "browser": "Safari",
            "page_views": 3,
            "interactions": 7,
        }
        
        session = update_session(db_session, "session_123", session_data)
        db_session.commit()
        
        assert session.id == "session_123"
        assert session.device_type == "mobile"
        assert session.page_views == 3
    
    def test_aggregate_daily_stats(self, db_session):
        # Create test events
        events_data = [
            {
                "event_id": "event_1",
                "event_name": "page_view",
                "page": "/dashboard",
                "session_id": "session_123",
                "user_id": "user_123",
            },
            {
                "event_id": "event_2",
                "event_name": "page_view",
                "page": "/dashboard",
                "session_id": "session_123",
                "user_id": "user_123",
            },
            {
                "event_id": "event_3",
                "event_name": "button_clicked",
                "page": "/dashboard",
                "component": "test",
                "session_id": "session_123",
            },
        ]
        
        track_batch_events(db_session, events_data)
        db_session.commit()
        
        # Aggregate
        pages_aggregated = aggregate_daily_stats(db_session)
        assert pages_aggregated > 0
        
        # Verify daily stats
        from app.analytics.models import ProductAnalyticsDaily
        daily = db_session.query(ProductAnalyticsDaily).filter_by(page="/dashboard").first()
        assert daily is not None
        assert daily.total_views == 2
        assert daily.unique_users == 1
        assert daily.total_interactions == 1
    
    def test_get_dashboard_overview(self, db_session):
        # Create test data
        events_data = [
            {
                "event_id": "event_1",
                "event_name": "page_view",
                "page": "/dashboard",
                "session_id": "session_123",
                "user_id": "user_123",
            },
        ]
        
        track_batch_events(db_session, events_data)
        db_session.commit()
        
        # Get dashboard
        dashboard = get_dashboard_overview(db_session, None, days=7)
        
        assert "active_users" in dashboard
        assert "total_sessions" in dashboard
        assert "top_pages" in dashboard
        assert dashboard["active_users"] == 1


class TestAnalyticsCache:
    """Test analytics caching."""
    
    def test_cache_dashboard(self):
        # This would require Redis mock in real tests
        # For now, just test the interface
        data = {"test": "data"}
        # set_cached_dashboard(7, data)
        # cached = get_cached_dashboard(7)
        # assert cached == data
        pass
    
    def test_invalidate_cache(self):
        # This would require Redis mock in real tests
        # invalidate_dashboard_cache()
        pass


class TestAnalyticsPrivacy:
    """Test privacy and data sanitization."""
    
    def test_sensitive_path_normalization(self):
        # Test that sensitive paths are normalized
        from app.analytics.service import normalize_path
        
        # These should be normalized to /[sensitive]
        assert normalize_path("/password") == "/[sensitive]"
        assert normalize_path("/reset-password") == "/[sensitive]"
        assert normalize_path("/auth/login") == "/[sensitive]"
        
        # These should not be normalized
        assert normalize_path("/dashboard") == "/dashboard"
        assert normalize_path("/crm/leads") == "/crm/leads"
    
    def test_metadata_sanitization(self):
        # Test that sensitive metadata is removed
        from app.analytics.service import sanitize_metadata
        
        metadata = {
            "component": "test",
            "password": "secret123",
            "token": "abc123",
            "user_action": "click",
        }
        
        sanitized = sanitize_metadata(metadata)
        
        assert "password" not in sanitized
        assert "token" not in sanitized
        assert sanitized["component"] == "test"
        assert sanitized["user_action"] == "click"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
