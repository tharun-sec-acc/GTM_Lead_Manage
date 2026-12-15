"""API endpoints for Tenant BYO Integrations."""

import time
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.dependencies import TenantContext, get_tenant_context, require_role
from app.auth.models import AuditLog
from app.conversations.providers import ChannelNotConfigured, ProviderError
from app.database import get_db
from app.tenant_integrations import service

router = APIRouter(prefix="/tenant-integrations", tags=["Tenant BYO Integrations"])


class SaveCredentialRequest(BaseModel):
    secrets: Dict[str, Any]
    settings: Dict[str, Any] = Field(default_factory=dict)


@router.get("")
def list_integrations(
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    """Lists third-party integrations with tenant-level configuration status."""
    return service.list_tenant_credentials(session, ctx.org_id)


@router.get("/marketplace")
def get_integration_marketplace(
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    """Integration marketplace view with connection status, telemetry summary, and troubleshooting."""
    items = service.list_tenant_credentials(session, ctx.org_id)
    return {
        "total": len(items),
        "connected_count": sum(1 for i in items if i["readiness"]["credentials_verified"]),
        "integrations": items,
    }


@router.post("/{provider}/rotate")
def rotate_integration_credentials(
    provider: str,
    data: SaveCredentialRequest,
    ctx: TenantContext = Depends(require_role("manager")),
    session: Session = Depends(get_db),
):
    """Rotates encrypted secrets for an existing tenant integration and logs audit event."""
    try:
        cred = service.save_tenant_credential(
            session=session,
            org_id=ctx.org_id,
            provider=provider,
            secret_data=data.secrets,
            public_settings=data.settings,
        )
        session.add(
            AuditLog(
                organization_id=ctx.org_id,
                user_id=ctx.user_id,
                action="integration.rotated",
                resource_type="tenant_integration",
                resource_id=provider,
                details={"provider": provider},
            )
        )
        session.commit()
        return {"status": "rotated", "provider": provider, "last_tested_at": cred.last_tested_at}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/{provider}")
def save_integration_credentials(
    provider: str,
    data: SaveCredentialRequest,
    ctx: TenantContext = Depends(require_role("manager")),
    session: Session = Depends(get_db),
):
    """Saves encrypted tenant credentials for third-party integrations (Razorpay, WhatsApp, Sarvam AI, Meta, Google)."""
    try:
        cred = service.save_tenant_credential(
            session=session,
            org_id=ctx.org_id,
            provider=provider,
            secret_data=data.secrets,
            public_settings=data.settings,
        )
        session.add(AuditLog(
            organization_id=ctx.org_id,
            user_id=ctx.user_id,
            action="integration.credentials_saved",
            resource_type="tenant_integration",
            resource_id=provider,
        ))
        session.commit()
        return {
            "status": "success",
            "provider": provider,
            "message": f"Successfully configured tenant credentials for {provider}.",
            "last_tested_at": cred.last_tested_at,
        }
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except IntegrityError as exc:
        raise HTTPException(status_code=409, detail="The integration changed while saving. Reload it and try again.") from exc


@router.delete("/{provider}")
def disconnect_integration(
    provider: str,
    ctx: TenantContext = Depends(require_role("manager")),
    session: Session = Depends(get_db),
):
    """Disconnects and deactivates a tenant's third-party integration credentials."""
    removed = service.revoke_tenant_credential(session, ctx.org_id, provider)
    if not removed:
        raise HTTPException(status_code=404, detail=f"No active configuration found for {provider}.")
    session.add(
        AuditLog(
            organization_id=ctx.org_id,
            user_id=ctx.user_id,
            action="integration.disconnected",
            resource_type="tenant_integration",
            resource_id=provider,
            details={"provider": provider},
        )
    )
    session.commit()
    return {"status": "disconnected", "provider": provider}


@router.get("/{provider}/telemetry")
def get_integration_telemetry(
    provider: str,
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    """Returns per-integration connection status, test counts, failure counts, and troubleshooting hints."""
    items = [c for c in service.list_tenant_credentials(session, ctx.org_id) if c["provider"] == provider]
    if not items:
        raise HTTPException(status_code=404, detail=f"Unknown integration provider: {provider}")
    item = items[0]
    telemetry = (item.get("public_settings") or {}).get("telemetry")
    telem = telemetry if isinstance(telemetry, dict) else {}
    return {
        "provider": provider,
        "name": item["name"],
        "status": item["status"],
        "is_configured": item["is_configured"],
        "using_tenant_credentials": item["using_tenant_credentials"],
        "last_tested_at": item["last_tested_at"],
        "telemetry": {
            "test_count": telem.get("test_count", 0),
            "success_count": telem.get("success_count", 0),
            "failed_count": telem.get("failed_count", 0),
            "last_mode": telem.get("last_mode", "not_tested"),
            "last_message": telem.get("last_message", "Not yet verified."),
            "last_latency_ms": telem.get("last_latency_ms", 0),
            "last_checked_at": telem.get("last_checked_at"),
        },
    }


# These checks validate configuration shape only. Set provider_verified only after
# a successful request to the provider using this workspace's saved credentials.
_REQUIRED_SETTINGS = {
    "razorpay": ("key_id", "key_secret"),
    "sarvam_ai": ("api_key",),
    "twilio": ("account_sid", "auth_token"),
    "exotel": ("exotel_sid", "exotel_token"),
    "plivo": ("auth_id", "auth_token"),
    "webrtc": ("stun_turn_server",),
    "apollo": ("api_key",),
    "meta_ads": ("app_id", "app_secret", "access_token"),
    "google_ads": ("customer_id", "developer_token"),
    "google_workspace": ("client_id", "client_secret"),
    "microsoft_graph": ("client_id", "client_secret"),
    "zoho_crm": ("client_id", "client_secret"),
    "vonage": ("application_id", "api_key", "api_secret", "private_key"),
}


@router.post("/{provider}/test")
def test_integration(
    provider: str,
    ctx: TenantContext = Depends(require_role("manager")),
    session: Session = Depends(get_db),
):
    """Verify live WhatsApp template access or validate the saved settings."""
    t0 = time.perf_counter()
    if provider != "whatsapp" and provider not in _REQUIRED_SETTINGS:
        raise HTTPException(status_code=404, detail="Unknown integration provider.")
    credential = service.get_saved_credential(session, ctx.org_id, provider, lock=True)
    if not credential:
        raise HTTPException(status_code=400, detail="Save workspace credentials before running this check.")

    try:
        if provider == "whatsapp":
            client = service.whatsapp_management_client(session, ctx.org_id, credential=credential)
            client.list_templates()
            mode = "provider_verified"
            message = "Meta confirmed access to WhatsApp message templates. Sending and webhooks require separate checks."
        elif provider == "vonage":
            from app.vonage.client import VonageAPIError, VonageClient
            secrets = service.read_saved_secrets(credential)
            vonage = VonageClient({k: str(v) for k, v in secrets.items()})
            balance = vonage.get_balance()
            mode = "provider_verified"
            message = (
                f"Vonage authenticated. Balance: {balance.get('value', '?')} "
                f"{balance.get('currency', '')}.".strip()
            )
        else:
            secrets = service.read_saved_secrets(credential)
            for key in _REQUIRED_SETTINGS[provider]:
                value = str(secrets.get(key) or "").strip().lower()
                if not value or "placeholder" in value or value.startswith("mock_"):
                    raise ValueError("Required credentials are missing. Review the saved integration settings.")
            mode = "credential_validated"
            message = "Required settings are present. No provider connection was tested."
        error_status = None
    except (ValueError, ChannelNotConfigured) as exc:
        mode, message, error_status = "missing_fields", str(exc), 400
    except ProviderError as exc:
        mode, message, error_status = "provider_check_failed", "Provider verification failed. Review credentials and access.", 502
    except Exception as exc:
        # Provider-specific clients (e.g. VonageAPIError) surface here.
        mode, message, error_status = "provider_check_failed", "Provider verification failed. Review credentials and access.", 502

    latency_ms = max(1, int((time.perf_counter() - t0) * 1000))
    service.record_integration_telemetry(
        session, credential, success=error_status is None, mode=mode,
        message=message, latency_ms=latency_ms,
    )
    session.commit()
    if error_status:
        raise HTTPException(status_code=error_status, detail=message)
    return {
        "success": True,
        "provider": provider,
        "verification_mode": mode,
        "latency_ms": latency_ms,
        "message": message,
    }
