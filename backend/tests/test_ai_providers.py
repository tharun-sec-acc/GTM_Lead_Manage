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
