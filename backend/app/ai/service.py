"""Universal AI provider layer.

Single entry point for structured JSON generation across providers:

- ``bedrock`` — AWS Bedrock Converse (existing implementation in ``app.bedrock``).
- ``openai_compatible`` — any OpenAI-style ``/chat/completions`` endpoint:
  OpenAI, Groq, Ollama, Azure OpenAI, Gemini's OpenAI-compat endpoint, etc.
- ``anthropic`` — Anthropic native Messages API (``/v1/messages``).

Provider selection order for a tenant:

1. Tenant integration credential (``tenant_integration_credentials`` row with
   ``provider`` in ``AI_TENANT_PROVIDERS``). ``settings_json`` carries
   ``base_url`` / ``model`` / ``provider_type``; ``credentials_encrypted``
   carries ``{"api_key": "..."}`` (encrypted at rest via ``encrypt_token``).
2. Platform environment defaults (``AI_PROVIDER``, ``OPENAI_COMPATIBLE_BASE_URL``,
   ``OPENAI_COMPATIBLE_API_KEY``, ``OPENAI_COMPATIBLE_MODEL``).
3. AWS Bedrock (current production default).

Anthropic's native Messages API is a documented follow-up; use its
OpenAI-compatible endpoint or Bedrock in the meantime.
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import bedrock
from app.auth.security import decrypt_token
from app.config import settings
from app.studio.models import TenantIntegrationCredential

logger = logging.getLogger("gtmprospecting.ai")

AI_TENANT_PROVIDERS = ("openai", "groq", "ollama", "gemini", "openai_compatible", "azure_openai", "anthropic")
DEFAULT_OPENAI_COMPAT_TIMEOUT = 120.0


@dataclass
class ProviderConfig:
    provider: str  # "bedrock" | "openai_compatible"
    model: str | None = None
    base_url: str | None = None
    api_key: str | None = None
    source: str = "default"  # tenant | env | default


def _credential_row(session: Session | None, org_id: str | None):
    if session is None or not org_id:
        return None
    return session.scalars(
        select(TenantIntegrationCredential)
        .where(
            TenantIntegrationCredential.organization_id == org_id,
            TenantIntegrationCredential.provider.in_(AI_TENANT_PROVIDERS),
            TenantIntegrationCredential.is_active == True,  # noqa: E712
        )
        .order_by(TenantIntegrationCredential.updated_at.desc())
    ).first()


def resolve_provider_config(session: Session | None = None, org_id: str | None = None) -> ProviderConfig:
    """Resolve which AI provider a tenant's requests should use."""
    row = _credential_row(session, org_id)
    if row is not None:
        cfg = dict(row.settings_json or {})
        provider_type = (cfg.get("provider_type") or row.provider or "openai_compatible").lower()
        api_key = None
        if row.credentials_encrypted:
            try:
                api_key = (json.loads(decrypt_token(row.credentials_encrypted)) or {}).get("api_key")
            except Exception:
                logger.warning("AI credential for org %s could not be decrypted", org_id)
        if provider_type == "bedrock":
            return ProviderConfig(provider="bedrock", source="tenant")
        if provider_type == "anthropic":
            return ProviderConfig(
                provider="anthropic",
                model=cfg.get("model") or getattr(settings, "anthropic_model", None),
                base_url=cfg.get("base_url") or getattr(settings, "anthropic_base_url", None),
                api_key=api_key,
                source="tenant",
            )
        return ProviderConfig(
            provider="openai_compatible",
            model=cfg.get("model") or getattr(settings, "openai_compatible_model", None),
            base_url=cfg.get("base_url") or getattr(settings, "openai_compatible_base_url", None),
            api_key=api_key,
            source="tenant",
        )

    env_provider = (getattr(settings, "ai_provider", "") or "").lower()
    if env_provider == "bedrock" or not env_provider:
        return ProviderConfig(provider="bedrock", source="default")
    if env_provider == "anthropic":
        return ProviderConfig(
            provider="anthropic",
            model=getattr(settings, "anthropic_model", None),
            base_url=getattr(settings, "anthropic_base_url", None),
            api_key=getattr(settings, "anthropic_api_key", None),
            source="env",
        )
    return ProviderConfig(
        provider="openai_compatible",
        model=getattr(settings, "openai_compatible_model", None),
        base_url=getattr(settings, "openai_compatible_base_url", None),
        api_key=getattr(settings, "openai_compatible_api_key", None),
        source="env",
    )


def _salvage_json(text: str):
    return bedrock._salvage_json(text)


def _openai_compatible_converse(
    instruction: str,
    data: dict,
    *,
    model: str | None,
    base_url: str | None,
    api_key: str | None,
    max_tokens: int,
) -> tuple[Any, dict]:
    base = (base_url or getattr(settings, "openai_compatible_base_url", "") or "").rstrip("/")
    key = api_key
    model_id = model or getattr(settings, "openai_compatible_model", "")
    if not base or not model_id:
        raise RuntimeError(
            "OpenAI-compatible provider is not configured: set base_url and model "
            "(tenant integration settings or OPENAI_COMPATIBLE_BASE_URL/MODEL)."
        )
    # base_url is expected to include the API version path, e.g.
    # https://api.openai.com/v1 or http://localhost:11434/v1
    url = f"{base}/chat/completions"
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    payload = {
        "model": model_id,
        "max_tokens": max_tokens,
        "messages": [
            {"role": "system", "content": instruction},
            {"role": "user", "content": json.dumps(data)},
        ],
        "response_format": {"type": "json_object"},
    }
    try:
        with httpx.Client(timeout=DEFAULT_OPENAI_COMPAT_TIMEOUT) as client:
            resp = client.post(url, headers=headers, json=payload)
    except httpx.HTTPError as exc:
        raise RuntimeError(f"AI provider request failed: {type(exc).__name__}") from exc
    if resp.status_code != 200:
        raise RuntimeError(f"AI provider error {resp.status_code}")
    body = resp.json()
    choice = (body.get("choices") or [{}])[0]
    message = choice.get("message") or {}
    text = (message.get("content") or "").strip()
    if not text:
        raise RuntimeError("AI provider returned an empty response.")

    parsed = None
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        parsed = _salvage_json(text)
    if parsed is None:
        raise RuntimeError("AI provider returned invalid JSON.")

    usage = body.get("usage") or {}
    return parsed, {
        "input_tokens": usage.get("prompt_tokens"),
        "output_tokens": usage.get("completion_tokens"),
        "provider": "openai_compatible",
        "model": model_id,
    }




def _anthropic_converse(
    instruction: str,
    data: dict,
    *,
    model: str | None,
    base_url: str | None,
    api_key: str | None,
    max_tokens: int,
) -> tuple[Any, dict]:
    """Anthropic native Messages API (/v1/messages)."""
    base = (base_url or getattr(settings, "anthropic_base_url", "") or "https://api.anthropic.com").rstrip("/")
    key = api_key
    model_id = model or getattr(settings, "anthropic_model", "")
    if not key or not model_id:
        raise RuntimeError(
            "Anthropic provider is not configured: set ANTHROPIC_API_KEY and ANTHROPIC_MODEL "
            "(tenant integration settings or environment)."
        )
    url = f"{base}/v1/messages"
    headers = {
        "Content-Type": "application/json",
        "x-api-key": key,
        "anthropic-version": getattr(settings, "anthropic_version", "") or "2023-06-01",
    }
    payload = {
        "model": model_id,
        "max_tokens": max_tokens,
        "system": instruction,
        "messages": [{"role": "user", "content": json.dumps(data)}],
    }
    try:
        with httpx.Client(timeout=DEFAULT_OPENAI_COMPAT_TIMEOUT) as client:
            resp = client.post(url, headers=headers, json=payload)
    except httpx.HTTPError as exc:
        raise RuntimeError(f"Anthropic request failed: {type(exc).__name__}") from exc
    if resp.status_code != 200:
        raise RuntimeError(f"Anthropic error {resp.status_code}")
    body = resp.json()
    text = "".join(
        part.get("text", "")
        for part in (body.get("content") or [])
        if isinstance(part, dict) and part.get("type") == "text"
    ).strip()
    if not text:
        raise RuntimeError("Anthropic returned an empty response.")
    parsed = None
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        parsed = _salvage_json(text)
    if parsed is None:
        raise RuntimeError("Anthropic returned invalid JSON.")
    usage = body.get("usage") or {}
    return parsed, {
        "input_tokens": usage.get("input_tokens"),
        "output_tokens": usage.get("output_tokens"),
        "provider": "anthropic",
        "model": model_id,
    }

def provider_configured(session: Session | None = None, org_id: str | None = None) -> bool:
    """True when the resolved provider has enough configuration to serve requests."""
    config = resolve_provider_config(session, org_id)
    if config.provider == "anthropic":
        key = config.api_key
        model = config.model or getattr(settings, "anthropic_model", "")
        return bool(key and model)
    if config.provider == "openai_compatible":
        base = config.base_url or getattr(settings, "openai_compatible_base_url", "")
        model = config.model or getattr(settings, "openai_compatible_model", "")
        return bool(base and model and (config.source != "tenant" or config.api_key))
    return bool(settings.aws_region and (settings.bedrock_model_id or settings.bedrock_api_key))


def converse_json(
    instruction: str,
    data: dict,
    *,
    session: Session | None = None,
    org_id: str | None = None,
    model_id: str | None = None,
    max_tokens: int = 4096,
    include_usage: bool = False,
):
    """Structured JSON generation routed through the tenant's AI provider.

    Returns the parsed payload, or ``(payload, usage)`` when ``include_usage``.
    Only platform providers may fall back to Bedrock. Raises RuntimeError
    with an actionable message when nothing is configured.
    """
    config = resolve_provider_config(session, org_id)
    if config.source == "tenant" and config.provider != "bedrock":
        if not config.api_key:
            raise RuntimeError("Tenant provider credentials are missing or invalid.")
        if config.base_url:
            from app.security_utils import validate_safe_url
            validate_safe_url(config.base_url, allowed_schemes=("https",))

    try:
        return _converse_with(config, instruction, data, model_id=model_id,
                              max_tokens=max_tokens, include_usage=include_usage)
    except RuntimeError as exc:
        # Fallback chain: if the environment provider fails and Bedrock is
        # configured at platform level, retry once against Bedrock.
        bedrock_ready = bool(
            settings.aws_region and (settings.bedrock_model_id or settings.bedrock_api_key)
        )
        if config.source == "tenant" or config.provider == "bedrock" or not bedrock_ready:
            raise
        logger.warning("AI provider %s failed (%s); falling back to Bedrock.", config.provider, type(exc).__name__)
        return _converse_with(
            ProviderConfig(provider="bedrock", source="fallback"),
            instruction, data, model_id=model_id,
            max_tokens=max_tokens, include_usage=include_usage,
        )


def _converse_with(
    config: ProviderConfig,
    instruction: str,
    data: dict,
    *,
    model_id: str | None,
    max_tokens: int,
    include_usage: bool,
):
    from app.observability import metrics as obs_metrics
    from app.observability.spans import business_span, error_category

    provider_name = config.provider
    requested_model = model_id or config.model
    started_attrs = {
        "ai.provider.name": provider_name,
        "ai.request.model": requested_model or "unknown",
        "ai.operation": "chat",
    }
    import time as _time

    start = _time.monotonic()
    input_tokens = output_tokens = None
    try:
        with business_span(
            f"ai.{provider_name}.converse",
            module="ai",
            operation="converse",
            attributes=started_attrs,
        ) as span:
            if config.provider == "openai_compatible":
                # Caller-supplied model ids that look like Bedrock identifiers
                # (ARNs or "vendor.model:version") must not be sent to OpenAI-style APIs.
                effective_model = model_id if model_id and ":" not in model_id else config.model
                parsed, usage = _openai_compatible_converse(
                    instruction,
                    data,
                    model=effective_model,
                    base_url=config.base_url,
                    api_key=config.api_key,
                    max_tokens=max_tokens,
                )
            elif config.provider == "anthropic":
                parsed, usage = _anthropic_converse(
                    instruction,
                    data,
                    model=model_id if model_id and ":" not in model_id else config.model,
                    base_url=config.base_url,
                    api_key=config.api_key,
                    max_tokens=max_tokens,
                )
            else:
                parsed, usage = bedrock.bedrock_converse_json(
                    instruction, data, model_id=model_id, include_usage=True, max_tokens=max_tokens
                )
            actual_model = usage.get("model") if isinstance(usage, dict) else None
            if actual_model:
                span.set_attribute("ai.response.model", str(actual_model)[:128])
            input_tokens = usage.get("input_tokens") if isinstance(usage, dict) else None
            output_tokens = usage.get("output_tokens") if isinstance(usage, dict) else None
            if input_tokens is not None:
                span.set_attribute("ai.usage.input_tokens", int(input_tokens))
            if output_tokens is not None:
                span.set_attribute("ai.usage.output_tokens", int(output_tokens))
            if config.source == "fallback":
                span.set_attribute("ai.fallback", True)
    except Exception:
        obs_metrics.record_ai_request(
            provider_name, requested_model, "error", _time.monotonic() - start
        )
        raise
    obs_metrics.record_ai_request(
        provider_name, requested_model, "success", _time.monotonic() - start,
        input_tokens=input_tokens, output_tokens=output_tokens,
    )

    if include_usage:
        return parsed, usage
    return parsed
