"""Multi-Tenant BYO Credentials and Integrations Manager."""

import json
import logging
from typing import Any, Dict, List, Optional

from cryptography.fernet import InvalidToken
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.security import decrypt_token, encrypt_token
from app.conversations.providers import ChannelNotConfigured, WhatsAppManagementClient
from app.config import settings
from app.studio.models import TenantIntegrationCredential, now

logger = logging.getLogger(__name__)

SUPPORTED_PROVIDERS = [
    # 1. Voice, WebCalling & Conversational AI Agents
    {
        "provider": "sarvam_ai",
        "name": "Sarvam AI Autonomous Voice Agents",
        "category": "voice_and_calling",
        "description": "Deploy autonomous Indian language voice bots (11 Indic languages: Hindi, Kannada, Tamil, Telugu, Marathi, Gujarati, etc.) for lead contextual calling.",
        "fields": [
            {"key": "api_key", "label": "Sarvam AI API Key", "type": "password", "placeholder": "sarvam_sk_..."},
            {"key": "default_language", "label": "Default Language", "type": "select", "options": ["hi-IN", "en-IN", "ta-IN", "te-IN", "kn-IN", "mr-IN", "gu-IN", "bn-IN", "ml-IN", "pa-IN", "od-IN"]},
            {"key": "default_voice", "label": "Preferred Native Voice", "type": "text", "placeholder": "meera / chandra / arvind"},
        ],
    },
    {
        "provider": "exotel",
        "name": "Exotel Indian Cloud Telephony",
        "category": "voice_and_calling",
        "description": "India's premier cloud telephony platform: 10-digit virtual business numbers, outbound click-to-call, parallel agent ringing, and DND compliance.",
        "fields": [
            {"key": "exotel_sid", "label": "Exotel Account SID", "type": "text", "placeholder": "insightpilotsenterprises"},
            {"key": "exotel_token", "label": "API Key / Token", "type": "password", "placeholder": "••••••••"},
            {"key": "caller_id", "label": "Virtual Caller ID / Landline Number", "type": "text", "placeholder": "080-47192834"},
            {"key": "subdomain", "label": "API Subdomain", "type": "text", "placeholder": "api.exotel.com"},
        ],
    },
    {
        "provider": "twilio",
        "name": "Twilio Voice & WebRTC Softphone",
        "category": "voice_and_calling",
        "description": "Global carrier telephony, programmable SIP trunking, in-browser WebRTC softphone audio, and two-way voice calling.",
        "fields": [
            {"key": "account_sid", "label": "Twilio Account SID", "type": "text", "placeholder": "AC12938471203948"},
            {"key": "auth_token", "label": "Auth Token", "type": "password", "placeholder": "••••••••"},
            {"key": "phone_number", "label": "Twilio Phone Number / Caller ID", "type": "text", "placeholder": "+12025550199 or +91..."},
            {"key": "twiml_app_sid", "label": "TwiML Application SID", "type": "text", "placeholder": "AP12938471203948"},
        ],
    },
    {
        "provider": "plivo",
        "name": "Plivo Voice & Carrier Trunking",
        "category": "voice_and_calling",
        "description": "Carrier-grade voice calling, SIP trunks, call recording, and automated voice campaigns.",
        "fields": [
            {"key": "auth_id", "label": "Plivo Auth ID", "type": "text", "placeholder": "MAMDY0NT..."},
            {"key": "auth_token", "label": "Plivo Auth Token", "type": "password", "placeholder": "••••••••"},
            {"key": "phone_number", "label": "Plivo Outbound Caller Number", "type": "text", "placeholder": "+9180..."},
        ],
    },
    {
        "provider": "vonage",
        "name": "Vonage Voice, SMS & Contact Center",
        "category": "voice_and_calling",
        "description": "Ericsson Vonage CPaaS: programmable Voice, SMS/Messages API, Video and Vonage Contact Center. Uses JWT (RS256) application auth plus OAuth2 client credentials for VCC.",
        "fields": [
            {"key": "application_id", "label": "Vonage Application ID", "type": "text", "placeholder": "xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx"},
            {"key": "api_key", "label": "API Key", "type": "text", "placeholder": "xxxxxxxx"},
            {"key": "api_secret", "label": "API Secret", "type": "password", "placeholder": "••••••••"},
            {"key": "private_key", "label": "Application Private Key (PEM)", "type": "password", "placeholder": "-----BEGIN PRIVATE KEY-----"},
            {"key": "region", "label": "VCC Region", "type": "select", "options": ["emea", "nam", "apac"]},
            {"key": "from_number", "label": "Vonage Sender Number", "type": "text", "placeholder": "+14155550100"},
        ],
    },
    {
        "provider": "webrtc",
        "name": "In-Browser WebCalling Gateway",
        "category": "voice_and_calling",
        "description": "Direct browser-to-browser WebRTC voice calling with zero carrier charges, instant click-to-call links for leads, and crystal-clear OPUS audio streaming.",
        "fields": [
            {"key": "stun_turn_server", "label": "STUN / TURN Server URL", "type": "text", "placeholder": "stun:stun.l.google.com:19302"},
            {"key": "signaling_domain", "label": "Signaling Gateway Domain", "type": "text", "placeholder": "webrtc.insightpilots.internal"},
            {"key": "audio_codec", "label": "Audio Codec", "type": "select", "options": ["OPUS (High Fidelity 48kHz)", "G.711u (Standard PSTN)", "G.722 (HD Voice)"]},
        ],
    },

    # 2. Messaging & WhatsApp
    {
        "provider": "whatsapp",
        "name": "Meta WhatsApp Cloud API",
        "category": "messaging",
        "description": "Send official Meta-approved WhatsApp templates, interactive CPQ deal links, and power 24/7 conversational bots.",
        "fields": [
            {"key": "phone_number_id", "label": "Phone Number ID", "type": "text", "placeholder": "10982347192834"},
            {"key": "waba_id", "label": "WhatsApp Business Account ID", "type": "text", "placeholder": "192837461928"},
            {"key": "access_token", "label": "Permanent System User Token", "type": "password", "placeholder": "EAAG..."},
            {"key": "verify_token", "label": "Webhook Verification Token", "type": "text", "placeholder": "custom_verify_secret"},
        ],
    },

    # 3. Payments & Commerce
    {
        "provider": "razorpay",
        "name": "Razorpay Payments & Subscriptions",
        "category": "payments",
        "description": "Collect CPQ payments, send UPI/Card payment links, and verify instant webhook callbacks directly into your corporate bank account.",
        "fields": [
            {"key": "key_id", "label": "Key ID", "type": "text", "placeholder": "rzp_live_..."},
            {"key": "key_secret", "label": "Key Secret", "type": "password", "placeholder": "••••••••"},
            {"key": "webhook_secret", "label": "Webhook Secret", "type": "password", "placeholder": "••••••••"},
        ],
    },

    # 4. Lead Intelligence & Inbound Ads
    {
        "provider": "apollo",
        "name": "Apollo.io Executive Prospector",
        "category": "lead_gen",
        "description": "Enrich decision-maker mobile numbers, verified corporate emails, and buying committees with 1-click CRM lead creation.",
        "fields": [
            {"key": "api_key", "label": "Apollo API Key", "type": "password", "placeholder": "ap_live_..."},
        ],
    },
    {
        "provider": "meta_ads",
        "name": "Meta Marketing API (Lead Ads)",
        "category": "lead_gen",
        "description": "Sync Facebook & Instagram lead forms and capture ad submissions automatically into InsightPilots pipelines.",
        "fields": [
            {"key": "app_id", "label": "Meta App ID", "type": "text", "placeholder": "1298371928"},
            {"key": "app_secret", "label": "Meta App Secret", "type": "password", "placeholder": "••••••••"},
            {"key": "access_token", "label": "User / Page Access Token", "type": "password", "placeholder": "EAAG..."},
        ],
    },
    {
        "provider": "google_ads",
        "name": "Google Ads Lead Extensions",
        "category": "lead_gen",
        "description": "Receive Google search and YouTube lead extensions directly into CRM pipelines with real-time deduplication.",
        "fields": [
            {"key": "developer_token", "label": "Google Ads Developer Token", "type": "password", "placeholder": "••••••••"},
            {"key": "customer_id", "label": "Google Ads Customer ID", "type": "text", "placeholder": "123-456-7890"},
            {"key": "lead_form_key", "label": "Lead Form Key (Webhook)", "type": "password", "placeholder": "••••••••"},
        ],
    },

    # 5. Productivity & CRM Sync
    {
        "provider": "google_workspace",
        "name": "Google Workspace & Gmail OAuth App",
        "category": "productivity",
        "description": "Enterprise Google Cloud OAuth App credentials for single-tenant domain white-labeling and corporate Gmail synchronization.",
        "fields": [
            {"key": "client_id", "label": "Google OAuth Client ID", "type": "text", "placeholder": "...apps.googleusercontent.com"},
            {"key": "client_secret", "label": "Google OAuth Client Secret", "type": "password", "placeholder": "••••••••"},
            {"key": "redirect_uri", "label": "Authorized Redirect URI", "type": "text", "placeholder": "https://your-crm.com/google/oauth/callback"},
        ],
    },
    {
        "provider": "microsoft_graph",
        "name": "Microsoft 365 & Azure Entra ID App",
        "category": "productivity",
        "description": "Azure Active Directory App credentials for enterprise Outlook mailbox sync, calendar booking, and Teams meetings.",
        "fields": [
            {"key": "client_id", "label": "Azure Client ID", "type": "text", "placeholder": "00000000-0000-0000-0000-000000000000"},
            {"key": "client_secret", "label": "Client Secret Value", "type": "password", "placeholder": "••••••••"},
            {"key": "tenant_id", "label": "Tenant ID (or 'common')", "type": "text", "placeholder": "common"},
            {"key": "redirect_uri", "label": "Redirect URI", "type": "text", "placeholder": "https://your-crm.com/microsoft/oauth/callback"},
        ],
    },
    {
        "provider": "zoho_crm",
        "name": "Zoho CRM Developer App",
        "category": "productivity",
        "description": "Custom Zoho API credentials to bi-directionally sync leads, contacts, deals, and accounts with Zoho CRM v8.",
        "fields": [
            {"key": "client_id", "label": "Zoho Client ID", "type": "text", "placeholder": "1000.XXXXX..."},
            {"key": "client_secret", "label": "Zoho Client Secret", "type": "password", "placeholder": "••••••••"},
            {"key": "accounts_domain", "label": "Accounts Domain", "type": "text", "placeholder": "https://accounts.zoho.in"},
        ],
    },
]


def list_tenant_credentials(session: Session, org_id: str) -> List[Dict[str, Any]]:
    """Returns integration catalog with configuration status and masked secrets."""
    existing_creds = session.scalars(
        select(TenantIntegrationCredential).where(
            TenantIntegrationCredential.organization_id == org_id
        )
    ).all()
    cred_map = {c.provider: c for c in existing_creds}

    results = []
    for p in SUPPORTED_PROVIDERS:
        provider_key = p["provider"]
        cred = cred_map.get(provider_key)
        has_tenant_keys = bool(cred and cred.credentials_encrypted and cred.is_active)

        # Check global environment fallback (for system admin fallback only)
        has_env_fallback = False
        if provider_key == "apollo" and getattr(settings, "apollo_api_key", None):
            has_env_fallback = True
        elif provider_key == "whatsapp" and getattr(settings, "whatsapp_access_token", None):
            has_env_fallback = True
        elif provider_key == "meta_ads" and getattr(settings, "meta_app_id", None):
            has_env_fallback = True
        elif provider_key == "google_ads" and getattr(settings, "google_ads_developer_token", None):
            has_env_fallback = True
        elif provider_key == "sarvam_ai" and getattr(settings, "sarvam_api_key", None):
            has_env_fallback = True

        status_text = "configured" if has_tenant_keys else ("env_fallback" if has_env_fallback else "not_configured")
        settings_data = dict(cred.settings_json or {}) if cred else {}
        lifecycle = settings_data.get("telemetry")
        verified = bool(
            has_tenant_keys
            and isinstance(lifecycle, dict)
            and lifecycle.get("last_mode") == "provider_verified"
            and cred.last_tested_at
        )
        if verified:
            status_text = "verified"
        last_tested_at = cred.last_tested_at if verified else None

        # Safely compute masked credentials so customers can see verified parameters in the UI
        masked: Dict[str, str] = {}
        if has_tenant_keys and cred and cred.credentials_encrypted:
            try:
                decrypted = json.loads(decrypt_token(cred.credentials_encrypted))
                for f in p["fields"]:
                    val = str(decrypted.get(f["key"]) or "")
                    if not val:
                        masked[f["key"]] = "—"
                    elif f["type"] == "password" or any(k in f["key"].lower() for k in ["secret", "token", "key", "auth"]):
                        if len(val) > 4:
                            masked[f["key"]] = "••••••••" + val[-4:]
                        else:
                            masked[f["key"]] = "••••••••"
                    else:
                        masked[f["key"]] = val
            except Exception as exc:
                logger.warning("Failed to mask credentials for %s: %s", provider_key, exc)
                for f in p["fields"]:
                    masked[f["key"]] = "••••••••"
        else:
            for f in p["fields"]:
                masked[f["key"]] = "—"

        results.append({
            "provider": provider_key,
            "name": p["name"],
            "category": p.get("category", "general"),
            "description": p["description"],
            "fields": p["fields"],
            "is_configured": has_tenant_keys or has_env_fallback,
            "is_tenant_level": has_tenant_keys,
            "fallback_to_env": has_env_fallback and not has_tenant_keys,
            "status": status_text,
            "readiness": {
                "configured": has_tenant_keys or has_env_fallback,
                "disabled": bool(cred and not cred.is_active),
                "credentials_verified": verified,
                "verified_operation": {
                    "whatsapp": "list_templates",
                    "vonage": "get_balance",
                }.get(provider_key) if verified else None,
                "last_check": lifecycle.get("last_mode") if isinstance(lifecycle, dict) else None,
                "degraded": bool(has_tenant_keys and isinstance(lifecycle, dict)
                                 and lifecycle.get("last_mode") == "provider_check_failed"),
                # Null means that the operation has no server-side evidence.
                "required_scopes_verified": None,
                "webhook_verified": None,
                "sandbox_verified": None,
                "live_delivery_verified": None,
            },
            "using_tenant_credentials": has_tenant_keys,
            "masked_credentials": masked,
            "settings": settings_data,
            "public_settings": settings_data,
            "last_tested_at": last_tested_at,
        })
    return results


def save_tenant_credential(
    session: Session,
    org_id: str,
    provider: str,
    secret_data: Dict[str, Any],
    public_settings: Dict[str, Any],
) -> TenantIntegrationCredential:
    """Securely encrypts and stores the tenant's third-party API credentials."""
    if not any(item["provider"] == provider for item in SUPPORTED_PROVIDERS):
        raise ValueError("Unknown integration provider.")
    public_settings = {key: value for key, value in public_settings.items() if key != "telemetry"}
    cred = session.scalar(
        select(TenantIntegrationCredential).where(
            TenantIntegrationCredential.organization_id == org_id,
            TenantIntegrationCredential.provider == provider,
        ).with_for_update()
    )
    if cred and cred.is_active:
        secret_data = {**read_saved_secrets(cred), **secret_data}
    if not secret_data:
        raise ValueError("Enter at least one credential value.")
    encrypted_bytes = encrypt_token(json.dumps(secret_data))

    if not cred:
        cred = TenantIntegrationCredential(
            organization_id=org_id,
            provider=provider,
            credentials_encrypted=encrypted_bytes,
            settings_json=public_settings or {},
            is_active=True,
            last_tested_at=None,
        )
        session.add(cred)
    else:
        cred.credentials_encrypted = encrypted_bytes
        cred.settings_json = public_settings or {}
        cred.is_active = True
        cred.last_tested_at = None
        cred.updated_at = now()

    session.flush()
    return cred


def revoke_tenant_credential(session: Session, org_id: str, provider: str) -> bool:
    """Deactivates/disconnects a tenant's stored credentials for `provider`."""
    cred = session.scalar(
        select(TenantIntegrationCredential).where(
            TenantIntegrationCredential.organization_id == org_id,
            TenantIntegrationCredential.provider == provider,
        )
    )
    if not cred or not cred.is_active:
        return False
    cred.is_active = False
    cred.updated_at = now()
    session.flush()
    return True


def record_integration_telemetry(
    session: Session,
    credential: TenantIntegrationCredential,
    *,
    success: bool,
    mode: str,
    message: str,
    latency_ms: int,
) -> None:
    """Record outcomes separately from the configuration supplied by the user."""
    settings_data = dict(credential.settings_json or {})
    previous = settings_data.get("telemetry")
    telemetry = dict(previous) if isinstance(previous, dict) else {}
    for key, increment in (
        ("test_count", 1), ("success_count", int(success)), ("failed_count", int(not success)),
    ):
        count = telemetry.get(key)
        telemetry[key] = (count if isinstance(count, int) and count >= 0 else 0) + increment
    telemetry.update(
        last_mode=mode, last_message=message, last_latency_ms=latency_ms,
        last_checked_at=now().isoformat(),
    )
    settings_data["telemetry"] = telemetry
    credential.settings_json = settings_data
    credential.last_tested_at = now() if success and mode == "provider_verified" else None
    credential.updated_at = now()


def get_saved_credential(
    session: Session, org_id: str, provider: str, *, lock: bool = False,
) -> TenantIntegrationCredential | None:
    query = select(TenantIntegrationCredential).where(
        TenantIntegrationCredential.organization_id == org_id,
        TenantIntegrationCredential.provider == provider,
        TenantIntegrationCredential.is_active.is_(True),
    )
    return session.scalar(query.with_for_update() if lock else query)


def read_saved_secrets(credential: TenantIntegrationCredential) -> dict:
    try:
        data = json.loads(decrypt_token(credential.credentials_encrypted))
    except (InvalidToken, TypeError, ValueError) as exc:
        raise ValueError("Saved credentials could not be read. Re-enter them in workspace integrations.") from exc
    if not isinstance(data, dict):
        raise ValueError("Saved credentials could not be read. Re-enter them in workspace integrations.")
    return data


def whatsapp_management_client(
    session: Session, org_id: str, *, credential: TenantIntegrationCredential | None = None,
) -> WhatsAppManagementClient:
    credential = credential or get_saved_credential(session, org_id, "whatsapp", lock=True)
    if not credential:
        raise ChannelNotConfigured("Connect a workspace WhatsApp Business Account in integrations.")
    secrets = read_saved_secrets(credential)
    return WhatsAppManagementClient(
        str(secrets.get("waba_id") or "").strip(),
        str(secrets.get("access_token") or "").strip(),
    )


def get_tenant_credential(session: Session, org_id: str, provider: str) -> Dict[str, Any]:
    """Retrieves decrypted secrets for the tenant, falling back to server environment if unconfigured."""
    cred = session.scalar(
        select(TenantIntegrationCredential).where(
            TenantIntegrationCredential.organization_id == org_id,
            TenantIntegrationCredential.provider == provider,
            TenantIntegrationCredential.is_active == True,
        )
    )
    if cred and cred.credentials_encrypted:
        try:
            raw_json = decrypt_token(cred.credentials_encrypted)
            data = json.loads(raw_json)
            if cred.settings_json:
                data.update(cred.settings_json)
            return data
        except Exception as exc:
            logger.error("Failed to decrypt tenant credential for %s: %s", provider, exc)

    # Server environment fallbacks
    if provider == "razorpay":
        if settings.environment.lower() == "production":
            return {}
        return {
            "key_id": getattr(settings, "razorpay_key_id", "") or "rzp_test_placeholder",
            "key_secret": getattr(settings, "razorpay_key_secret", "") or "rzp_secret_placeholder",
            "webhook_secret": getattr(settings, "razorpay_webhook_secret", "") or "",
        }
    elif provider == "whatsapp":
        return {
            "access_token": getattr(settings, "whatsapp_access_token", "") or "",
            "phone_number_id": getattr(settings, "whatsapp_phone_number_id", "") or "",
            "waba_id": getattr(settings, "whatsapp_business_account_id", "") or "",
            "verify_token": getattr(settings, "whatsapp_webhook_verify_token", "") or "insightpilots_verify",
        }
    elif provider == "sarvam_ai":
        return {
            "api_key": getattr(settings, "sarvam_api_key", ""),
            "default_language": "hi-IN",
            "default_voice": "meera",
        }
    elif provider == "apollo":
        return {
            "api_key": getattr(settings, "apollo_api_key", "") or "",
        }
    elif provider == "meta_ads":
        return {
            "app_id": getattr(settings, "meta_app_id", "") or "",
            "app_secret": getattr(settings, "meta_app_secret", "") or "",
            "access_token": "",
            "verify_token": getattr(settings, "meta_webhook_verify_token", "") or "",
        }
    elif provider == "google_ads":
        return {
            "developer_token": getattr(settings, "google_ads_developer_token", "") or "",
            "client_id": getattr(settings, "google_ads_client_id", "") or "",
            "client_secret": getattr(settings, "google_ads_client_secret", "") or "",
            "customer_id": getattr(settings, "google_ads_customer_id", "") or "",
            "lead_form_key": getattr(settings, "google_lead_form_key", "") or "",
        }
    elif provider == "twilio":
        return {
            "account_sid": getattr(settings, "twilio_account_sid", "") or "",
            "auth_token": getattr(settings, "twilio_auth_token", "") or "",
            "phone_number": getattr(settings, "twilio_phone_number", "") or "+1-555-0100",
            "twiml_app_sid": getattr(settings, "twilio_twiml_app_sid", "") or "",
        }
    elif provider == "vonage":
        return {
            "application_id": getattr(settings, "vonage_application_id", "") or "",
            "api_key": getattr(settings, "vonage_api_key", "") or "",
            "api_secret": getattr(settings, "vonage_api_secret", "") or "",
            "private_key": getattr(settings, "vonage_private_key", "") or "",
            "region": getattr(settings, "vonage_region", "emea") or "emea",
            "from_number": getattr(settings, "vonage_from_number", "") or "",
        }
    elif provider == "exotel":
        return {
            "exotel_sid": getattr(settings, "exotel_sid", "") or "",
            "exotel_token": getattr(settings, "exotel_token", "") or "",
            "caller_id": getattr(settings, "exotel_caller_id", "") or "080-47192834",
            "subdomain": "api.exotel.com",
        }
    elif provider == "plivo":
        return {
            "auth_id": getattr(settings, "plivo_auth_id", "") or "",
            "auth_token": getattr(settings, "plivo_auth_token", "") or "",
            "phone_number": getattr(settings, "plivo_phone_number", "") or "",
        }
    elif provider == "webrtc":
        return {
            "stun_turn_server": "stun:stun.l.google.com:19302",
            "signaling_domain": "webrtc.insightpilots.internal",
            "audio_codec": "OPUS (High Fidelity 48kHz)",
        }
    elif provider == "google_workspace":
        return {
            "client_id": getattr(settings, "google_client_id", "") or "",
            "client_secret": getattr(settings, "google_client_secret", "") or "",
            "redirect_uri": getattr(settings, "google_redirect_uri", "") or "",
        }
    elif provider == "microsoft_graph":
        return {
            "client_id": getattr(settings, "microsoft_client_id", "") or "",
            "client_secret": getattr(settings, "microsoft_client_secret", "") or "",
            "tenant_id": getattr(settings, "microsoft_tenant_id", "") or "common",
            "redirect_uri": getattr(settings, "microsoft_redirect_uri", "") or "",
        }
    elif provider == "zoho_crm":
        return {
            "client_id": getattr(settings, "zoho_client_id", "") or "",
            "client_secret": getattr(settings, "zoho_client_secret", "") or "",
            "accounts_domain": getattr(settings, "zoho_accounts_domain", "https://accounts.zoho.in"),
        }
    return {}
