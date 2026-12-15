"""Tests for the universal AI provider layer (app.ai)."""
import json

import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import bedrock
from app.ai import service as ai_service
from app.main import app  # noqa: F401  (imports every module so all tables are mapped)
from app.auth.models import Organization
from app.auth.security import encrypt_token
from app.config import settings
from app.database import Base
from app.studio.models import TenantIntegrationCredential


@pytest.fixture
def db(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'ai_test.db'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as session:
        session.add(Organization(id="org-ai", name="AI Org", slug="ai-org", plan="pro"))
        session.commit()
    yield factory
    engine.dispose()


def test_default_provider_is_bedrock(db):
    with db() as session:
        cfg = ai_service.resolve_provider_config(session, "org-ai")
    assert cfg.provider == "bedrock"
    assert cfg.source == "default"


def test_env_openai_compatible_provider(db, monkeypatch):
    monkeypatch.setattr(settings, "ai_provider", "openai_compatible")
    monkeypatch.setattr(settings, "openai_compatible_base_url", "https://api.example.com/v1")
    monkeypatch.setattr(settings, "openai_compatible_model", "test-model")
    with db() as session:
        cfg = ai_service.resolve_provider_config(session, "org-ai")
    assert cfg.provider == "openai_compatible"
    assert cfg.source == "env"
    assert cfg.base_url == "https://api.example.com/v1"


def test_tenant_credential_overrides_platform(db, monkeypatch):
    monkeypatch.setattr(settings, "ai_provider", "bedrock")
    with db() as session:
        session.add(
            TenantIntegrationCredential(
                organization_id="org-ai",
                provider="groq",
                credentials_encrypted=encrypt_token(json.dumps({"api_key": "gsk_test"})),
                settings_json={"provider_type": "openai_compatible", "base_url": "https://api.groq.com/openai/v1", "model": "llama-3.3-70b"},
                is_active=True,
            )
        )
        session.commit()
        cfg = ai_service.resolve_provider_config(session, "org-ai")
    assert cfg.provider == "openai_compatible"
    assert cfg.source == "tenant"
    assert cfg.api_key == "gsk_test"
    assert cfg.model == "llama-3.3-70b"


def test_converse_json_openai_compatible(monkeypatch):
    captured = {}

    def handler(request):
        captured["url"] = str(request.url)
        captured["auth"] = request.headers.get("authorization")
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": json.dumps({"answer": 42})}}],
                "usage": {"prompt_tokens": 11, "completion_tokens": 7},
            },
        )

    real_client = httpx.Client
    monkeypatch.setattr(
        ai_service.httpx,
        "Client",
        lambda *a, **k: real_client(transport=httpx.MockTransport(handler), timeout=5),
    )
    monkeypatch.setattr(settings, "ai_provider", "openai_compatible")
    monkeypatch.setattr(settings, "openai_compatible_base_url", "https://api.example.com/v1")
    monkeypatch.setattr(settings, "openai_compatible_model", "test-model")
    monkeypatch.setattr(settings, "openai_compatible_api_key", "sk-test")

    parsed, usage = ai_service.converse_json("Return JSON.", {"q": 1}, include_usage=True)
    assert parsed == {"answer": 42}
    assert usage["input_tokens"] == 11
    assert usage["output_tokens"] == 7
    assert captured["url"] == "https://api.example.com/v1/chat/completions"
    assert captured["auth"] == "Bearer sk-test"


def test_converse_json_falls_back_to_bedrock(monkeypatch):
    monkeypatch.setattr(settings, "ai_provider", "bedrock")
    calls = {}

    def fake_converse(instruction, data, model_id=None, include_usage=False, max_tokens=4096):
        calls["hit"] = True
        return {"ok": True}, {"input_tokens": 3, "output_tokens": 4}

    monkeypatch.setattr(bedrock, "bedrock_converse_json", fake_converse)
    parsed = ai_service.converse_json("Return JSON.", {})
    assert parsed == {"ok": True}
    assert calls["hit"]


def test_openai_compatible_requires_configuration(monkeypatch):
    monkeypatch.setattr(settings, "ai_provider", "openai_compatible")
    monkeypatch.setattr(settings, "openai_compatible_base_url", "")
    monkeypatch.setattr(settings, "openai_compatible_model", "")
    with pytest.raises(RuntimeError, match="not configured"):
        ai_service.converse_json("Return JSON.", {})


def test_converse_json_anthropic_native(monkeypatch):
    captured = {}

    def handler(request):
        captured["url"] = str(request.url)
        captured["key"] = request.headers.get("x-api-key")
        captured["version"] = request.headers.get("anthropic-version")
        import json as _json
        body = _json.loads(request.content)
        captured["model"] = body["model"]
        return httpx.Response(
            200,
            json={
                "content": [{"type": "text", "text": json.dumps({"answer": 7})}],
                "usage": {"input_tokens": 5, "output_tokens": 3},
            },
        )

    real_client = httpx.Client
    monkeypatch.setattr(
        ai_service.httpx,
        "Client",
        lambda *a, **k: real_client(transport=httpx.MockTransport(handler), timeout=5),
    )
    monkeypatch.setattr(settings, "ai_provider", "anthropic")
    monkeypatch.setattr(settings, "anthropic_api_key", "sk-ant-test")
    monkeypatch.setattr(settings, "anthropic_model", "claude-test")

    parsed, usage = ai_service.converse_json("Return JSON.", {"q": 1}, include_usage=True)
    assert parsed == {"answer": 7}
    assert usage["provider"] == "anthropic"
    assert captured["url"].endswith("/v1/messages")
    assert captured["key"] == "sk-ant-test"
    assert captured["version"] == "2023-06-01"
    assert captured["model"] == "claude-test"


def test_converse_json_falls_back_to_bedrock_on_provider_failure(monkeypatch):
    """A failing tenant provider retries once against configured Bedrock."""
    monkeypatch.setattr(settings, "ai_provider", "anthropic")
    monkeypatch.setattr(settings, "anthropic_api_key", "sk-ant-test")
    monkeypatch.setattr(settings, "anthropic_model", "claude-test")
    monkeypatch.setattr(settings, "aws_region", "us-east-1")
    monkeypatch.setattr(settings, "bedrock_model_id", "test-model")

    def failing_handler(request):
        return httpx.Response(500, text="boom")

    real_client = httpx.Client
    monkeypatch.setattr(
        ai_service.httpx,
        "Client",
        lambda *a, **k: real_client(transport=httpx.MockTransport(failing_handler), timeout=5),
    )

    bedrock_calls = {}

    def fake_bedrock(instruction, data, model_id=None, include_usage=False, max_tokens=4096):
        bedrock_calls["hit"] = True
        return {"ok": True}, {"input_tokens": 1, "output_tokens": 2}

    monkeypatch.setattr(bedrock, "bedrock_converse_json", fake_bedrock)
    parsed = ai_service.converse_json("Return JSON.", {})
    assert parsed == {"ok": True}
    assert bedrock_calls["hit"]


def test_tenant_provider_cannot_inherit_platform_key_or_fallback(db, monkeypatch):
    monkeypatch.setattr(settings, "openai_compatible_api_key", "platform-only")
    with db() as session:
        session.add(TenantIntegrationCredential(
            organization_id="org-ai", provider="groq", credentials_encrypted=b"",
            settings_json={"base_url": "https://example.test/v1", "model": "test"},
            is_active=True,
        ))
        session.commit()
        assert not ai_service.provider_configured(session, "org-ai")
        monkeypatch.setattr(ai_service, "_converse_with", lambda *a, **k: pytest.fail("unexpected call"))
        with pytest.raises(RuntimeError, match="credentials"):
            ai_service.converse_json("test", {}, session=session, org_id="org-ai")
