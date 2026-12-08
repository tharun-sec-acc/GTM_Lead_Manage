import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.database import Base, get_db
from app.main import app
from app.tasks import ping_task


@pytest.fixture
def client(tmp_path, monkeypatch):
    """Test client with isolated SQLite database."""
    engine = create_engine(f"sqlite:///{tmp_path / 'ops_test.db'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def override():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override
    yield TestClient(app)
    app.dependency_overrides.pop(get_db, None)


def test_health_liveness_endpoints(client):
    """Verify both /health and /api/health return 200 with healthy status."""
    for path in ["/health", "/api/health"]:
        res = client.get(path)
        assert res.status_code == 200, f"{path} returned {res.status_code}"
        data = res.json()
        assert data.get("status") == "ok"
        assert data.get("healthy") is True
        assert data.get("service") == "gtmprospecting-api"
        assert "timestamp" in data


def test_ready_readiness_probe(client, monkeypatch):
    """Verify readiness probe checks DB and Redis correctly."""
    # Test healthy response when redis ping passes
    monkeypatch.setattr("redis.Redis.from_url", lambda url, socket_timeout=None: type("MockRedis", (), {"ping": lambda s: True})())
    
    for path in ["/ready", "/api/ready"]:
        res = client.get(path)
        assert res.status_code == 200, f"{path} failed: {res.text}"
        data = res.json()
        assert data.get("status") == "ready"
        assert data.get("checks", {}).get("database") == "connected"
        assert data.get("checks", {}).get("redis") == "connected"
        assert data.get("version") == settings.app_version
        assert data.get("commit_sha") == settings.git_commit_sha


def test_ready_readiness_failure_on_redis_down(client, monkeypatch):
    """Verify readiness returns 503 when Redis broker is unreachable."""
    def _fail_redis(url, socket_timeout=None):
        raise ConnectionError("Redis connection refused")

    monkeypatch.setattr("redis.Redis.from_url", _fail_redis)
    res = client.get("/ready")
    assert res.status_code == 503
    data = res.json()
    assert data.get("status") == "not_ready"
    assert data["checks"]["redis"] == "error: unavailable"
    assert "Redis connection refused" not in res.text


def test_version_visibility_endpoints(client):
    """Verify /version and /api/version expose git commit, release version, and features."""
    for path in ["/version", "/api/version"]:
        res = client.get(path)
        assert res.status_code == 200, f"{path} returned {res.status_code}"
        data = res.json()
        assert data.get("service") == "gtmprospecting-api"
        assert data.get("version") == settings.app_version
        assert data.get("commit_sha") == settings.git_commit_sha
        assert "uptime_seconds" in data
        assert isinstance(data["uptime_seconds"], (int, float))
        assert "python_version" in data
        features = data.get("features", {})
        assert features.get("crm_pipelines") is True
        assert features.get("commerce_cpq") is True
        assert features.get("customer_portal") is True


def test_environment_validation_logic(monkeypatch):
    """Verify configuration validation warns or detects insecure production secrets."""
    # In development mode, no critical warnings
    monkeypatch.setattr(settings, "environment", "development")
    dev_warnings = settings.validate_environment()
    assert len(dev_warnings) == 0

    # In production mode with default secret, critical warning is generated
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "jwt_secret_key", "gtm-production-super-secret-key-change-in-env-minimum-32-chars-2026")
    monkeypatch.setattr(settings, "auth_allow_anonymous_fallback", True)
    monkeypatch.setattr(settings, "cookie_secure", False)
    
    prod_warnings = settings.validate_environment()
    assert "jwt_secret_key" in prod_warnings
    assert "auth_allow_anonymous_fallback" in prod_warnings
    assert "cookie_secure" in prod_warnings
    monkeypatch.setattr(settings, "jwt_secret_key", "GENERATE_SECURE_RANDOM_HEX_AT_LEAST_32_CHARACTERS_FOR_JWT_AND_AES256")
    monkeypatch.setattr(settings, "database_url", "postgresql://user:GENERATE_STRONG_DATABASE_PASSWORD_HERE@db/main")
    assert {"jwt_secret_key", "database_url"} <= settings.validate_environment().keys()


def test_production_requires_explicit_https_origins(monkeypatch):
    monkeypatch.setattr(settings, "environment", "production")
    for value in ("*", "http://app.example", "https://*.example", "https://app.example/"):
        monkeypatch.setattr(settings, "cors_allowed_origins", value)
        assert "cors_allowed_origins" in settings.validate_environment()

    monkeypatch.setattr(settings, "cors_allowed_origins", "https://app.example, https://api.example:8443")
    assert "cors_allowed_origins" not in settings.validate_environment()


def test_celery_ping_task():
    """Verify the Celery ping health task responds with pong."""
    assert ping_task() == "pong"
