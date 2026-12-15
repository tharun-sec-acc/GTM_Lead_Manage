import logging
import os
from pathlib import Path
from urllib.parse import urlsplit
from dotenv import dotenv_values
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger("gtmprospecting.config")


def _is_https_origin(origin: str) -> bool:
    try:
        parsed = urlsplit(origin)
        return (
            parsed.scheme == "https"
            and bool(parsed.hostname)
            and parsed.username is None
            and parsed.password is None
            and parsed.port != 0
            and origin == f"https://{parsed.netloc}"
            and not any(char.isspace() or char in "*\\" for char in origin)
        )
    except ValueError:
        return False


class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg://prospecting:prospecting@db:5432/prospecting"
    redis_url: str = "redis://redis:6379/0"
    apollo_api_key: str = ""
    gmail_address: str = ""
    gmail_app_password: str = ""
    mail_send_enabled: bool = False
    verification_resend_cooldown_seconds: int = 60
    inbound_mail_webhook_token: str = ""
    inbound_mail_organization_id: str = ""
    allow_provider_simulation: bool = False
    mail_unsubscribe_enabled: bool = True
    tracking_enabled: bool = False
    public_base_url: str = ""
    daily_send_limit: int = 50
    aws_region: str = ""
    aws_s3_bucket: str = "gtmprospecting-meeting-artifacts"
    aws_s3_upload_enabled: bool = False
    aws_access_key_id: str = ""
    aws_secret_access_key: str = ""
    bedrock_api_key: str = ""
    bedrock_model_id: str = "amazon.nova-micro-v1:0"
    # Platform-level AI provider defaults; tenants can override via
    # tenant_integration_credentials (provider in openai/groq/ollama/gemini/
    # openai_compatible/azure_openai). "bedrock" or empty = AWS Bedrock.
    ai_provider: str = "bedrock"
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-sonnet-4-5"
    anthropic_base_url: str = ""
    anthropic_version: str = "2023-06-01"
    openai_compatible_base_url: str = ""
    openai_compatible_api_key: str = ""
    openai_compatible_model: str = ""
    market_suggestions_model: str = "qwen2.5:3b-instruct"
    market_suggestions_ollama_url: str = "http://127.0.0.1:11434"
    market_suggestions_user_agent: str = ""
    sec_edgar_user_agent: str = ""
    market_suggestions_searxng_url: str = ""
    market_suggestions_verify_registry: bool = True
    company_intelligence_enabled: bool = False
    research_browser_enabled: bool = False
    research_browser_wait_ms: int = 10000
    research_search_provider: str = ""
    research_search_api_key: str = ""
    research_discovery_enabled: bool = True
    research_discovery_max_candidates: int = 30
    research_discovery_max_domains: int = 12
    research_discovery_max_candidates_per_domain: int = 4
    research_discovery_min_score: float = 0.45
    research_discovery_max_bytes: int = 4_000_000
    research_discovery_deadline_seconds: int = 90
    research_discovery_wikipedia_enabled: bool = True
    research_discovery_sec_enabled: bool = True
    research_discovery_gleif_enabled: bool = True
    research_max_concurrent_agents: int = 3
    research_max_pages_per_company: int = 25
    research_max_crawl_depth: int = 3
    research_request_timeout: int = 20
    research_max_duration_seconds: int = 180
    research_cache_ttl_hours: int = 24
    research_max_retries: int = 2
    research_max_content_size: int = 3_000_000
    research_max_total_content_size: int = 15_000_000
    research_daily_budget: int = 100
    research_daily_bedrock_calls: int = 500
    research_daily_source_bytes: int = 50_000_000
    microsoft_tenant_id: str = ""
    microsoft_client_id: str = ""
    microsoft_client_secret: str = ""
    microsoft_redirect_uri: str = "http://localhost:8000/microsoft/oauth/callback"
    microsoft_organizer_email: str = ""
    microsoft_token_encryption_key: str = ""
    microsoft_graph_base_url: str = "https://graph.microsoft.com/v1.0"
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:8000/google/oauth/callback"
    # Google Sign-In (login page). Uses the same OAuth client as Workspace;
    # the client must list google_login_redirect_uri as an authorized
    # redirect URI. Empty → derived from the request host at /auth/google/callback.
    google_login_redirect_uri: str = ""
    frontend_base_url: str = "http://localhost:3000"
    google_workspace_organizer_email: str = ""
    market_feed_organization_id: str = ""
    booking_calendar_organization_id: str = ""
    google_token_encryption_key: str = ""
    google_calendar_enabled: bool = True
    google_meet_enabled: bool = True
    google_drive_enabled: bool = True
    google_workspace_events_enabled: bool = False
    meeting_timezone: str = "UTC"
    meeting_duration_minutes: int = 30
    meeting_workday_start_hour: int = 9
    meeting_workday_end_hour: int = 17
    meeting_booking_window_days: int = 30
    zoho_client_id: str = ""
    zoho_client_secret: str = ""
    zoho_redirect_uri: str = "http://localhost:8000/zoho/oauth/callback"
    zoho_accounts_domain: str = "https://accounts.zoho.in"
    zoho_api_domain: str = "https://www.zohoapis.in"
    zoho_crm_api_version: str = "v8"
    zoho_token_encryption_key: str = ""
    zoho_sync_enabled: bool = True

    # LinkedIn OAuth 2.0 (Sign In with LinkedIn OIDC + Share on LinkedIn)
    linkedin_client_id: str = ""
    linkedin_client_secret: str = ""
    linkedin_redirect_uri: str = "http://localhost:8000/linkedin/oauth/callback"
    linkedin_scopes: str = "openid profile email w_member_social"
    linkedin_token_encryption_key: str = ""

    # Twilio OAuth 2.0 (Authorization Code grant — org-level OAuth apps)
    twilio_oauth_client_id: str = ""
    twilio_oauth_client_secret: str = ""
    twilio_oauth_redirect_uri: str = "http://localhost:8000/twilio/oauth/callback"
    twilio_oauth_scopes: str = "offline_access"

    # Vonage (Ericsson) CPaaS — JWT app auth + VCC OAuth2 client credentials
    vonage_application_id: str = ""
    vonage_api_key: str = ""
    vonage_api_secret: str = ""
    vonage_private_key: str = ""
    vonage_region: str = "emea"
    vonage_from_number: str = ""

    # Telephony engine (carrier-independent calling)
    telephony_enabled: bool = True
    telephony_simulator_enabled: bool = False
    telephony_managed_calling_enabled: bool = False
    telephony_default_concurrency: int = 5
    telephony_max_call_duration_seconds: int = 14400
    telephony_recording_enabled: bool = True
    telephony_recording_retention_days: int = 90
    telephony_transcription_enabled: bool = True
    telephony_ai_analysis_enabled: bool = True
    # Webhook base URL used for provider status callbacks (public HTTPS URL).
    telephony_webhook_base_url: str = ""

    # Asterisk / self-hosted engine (ARI is internal-only; never public)
    asterisk_ari_url: str = ""
    asterisk_ari_username: str = ""
    asterisk_ari_password: str = ""
    asterisk_ws_url: str = ""
    asterisk_webhook_secret: str = ""
    telephony_ice_servers: list = []

    # BYO carrier env fallbacks (tenant vault takes precedence)
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_phone_number: str = ""
    twilio_twiml_app_sid: str = ""
    twilio_api_key_sid: str = ""
    twilio_api_key_secret: str = ""
    vonage_connection_id: str = ""
    vonage_webhook_public_key: str = ""
    telnyx_api_key: str = ""
    telnyx_connection_id: str = ""
    telnyx_webhook_public_key: str = ""

    # Multi-Tenant SaaS & Auth Settings
    jwt_secret_key: str = "gtm-production-super-secret-key-change-in-env-minimum-32-chars-2026"
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 120
    jwt_refresh_token_expire_days: int = 14
    cors_allowed_origins: str = "http://localhost:3000,http://127.0.0.1:3000,http://0.0.0.0:3000,http://[::1]:3000"
    cookie_secure: bool = False
    cookie_samesite: str = "lax"
    cookie_domain: str | None = None
    default_org_name: str = "Default Organization"
    default_org_slug: str = "default-org"
    auth_enabled: bool = True
    # Opt-in legacy behaviour: serve the default tenant to unauthenticated
    # callers. Off by default because it exposes tenant data to anyone who can
    # reach the API, and it is always ignored when environment=production.
    auth_allow_anonymous_fallback: bool = False
    app_public_url: str = "http://localhost:3000"  # Frontend base URL used in verification emails
    email_verification_enforced: bool = True  # Block login until the email address is verified

    # Billing & Subscription Foundation
    billing_default_plan_code: str = "growth"
    billing_currency: str = "INR"
    # Kill switch: when false, metered limits are reported but never enforced.
    billing_enforce_limits: bool = True

    # Advertising & Lead Capture (Release 3)
    advertising_enabled: bool = True
    advertising_sync_enabled: bool = True
    meta_app_id: str = ""
    meta_app_secret: str = ""
    meta_webhook_verify_token: str = ""
    meta_graph_version: str = "v21.0"
    # Facebook Login for Business (WhatsApp + Messenger + Instagram OAuth)
    meta_oauth_redirect_uri: str = "http://localhost:8000/meta/oauth/callback"
    meta_oauth_scopes: str = ""
    # Embedded Signup configuration_id from the Meta app dashboard (optional;
    # when set, authorize uses config_id instead of scope for WhatsApp signup).
    meta_oauth_config_id: str = ""
    google_ads_client_id: str = ""
    google_ads_client_secret: str = ""
    google_ads_developer_token: str = ""
    google_ads_login_customer_id: str = ""
    google_ads_api_version: str = "v19"
    google_lead_form_key: str = ""

    # Omnichannel inbox (Release 4)
    # Kill switch: no email/WhatsApp/SMS message leaves the system unless true.
    conversation_send_enabled: bool = False
    sms_inbound_webhook_key: str = ""

    # Razorpay Gateway (Platform InsightPilots & Tenant Fallback)
    razorpay_key_id: str = "rzp_test_placeholder"
    razorpay_key_secret: str = "rzp_secret_placeholder"
    razorpay_webhook_secret: str = ""

    # Authentication request throttling (Redis-backed, falls back to memory)
    rate_limit_enabled: bool = True

    # Deployment & Operations Metadata
    environment: str = "development"
    app_version: str = "1.0.0"
    git_commit_sha: str = os.getenv("GIT_COMMIT_SHA", os.getenv("COMMIT_SHA", "c5e983e"))
    build_date: str = os.getenv("BUILD_DATE", "2026-11-24")
    celery_worker_concurrency: int = 4
    celery_max_tasks_per_child: int = 1000

    # OpenTelemetry observability — traces, metrics and logs exported over OTLP/HTTP.
    # Disabled by default; enable with OTEL_ENABLED=true or by setting
    # OTEL_EXPORTER_OTLP_ENDPOINT. Standard OTEL_SDK_DISABLED=true always wins.
    otel_enabled: bool = False
    otel_exporter_otlp_endpoint: str = "http://localhost:4318"
    otel_service_name: str = "insightpilots-api"
    otel_metrics_enabled: bool = True
    otel_logs_enabled: bool = True

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    def __init__(self, **values):
        # Accept a legacy dotenv typo with whitespace after the key while deployments migrate to BEDROCK_API_KEY.
        if not values.get("bedrock_api_key"):
            env_path = Path(values.get("_env_file") or ".env")
            if env_path.exists():
                parsed = dotenv_values(env_path)
                values["bedrock_api_key"] = parsed.get("BEDROCK_API_KEY") or parsed.get("BEDROCK_API_KEY ") or ""
        super().__init__(**values)

    @property
    def provider_simulation_active(self) -> bool:
        return self.allow_provider_simulation and self.environment.lower() != "production"

    def booking_calendar_available_to(self, organization_id: str | None) -> bool:
        return self.environment.lower() != "production" or bool(
            self.booking_calendar_organization_id and organization_id == self.booking_calendar_organization_id
        )

    @property
    def anonymous_fallback_active(self) -> bool:
        """Anonymous tenant fallback never applies to a production deployment."""
        return self.auth_allow_anonymous_fallback and self.environment.lower() != "production"

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_allowed_origins.split(",") if origin.strip()]

    def validate_environment(self) -> dict[str, str]:
        """Validate critical environment configurations, especially in production mode."""
        warnings: dict[str, str] = {}
        is_prod = self.environment.lower() == "production"

        if is_prod:
            example_secrets = {
                "gtm-production-super-secret-key-change-in-env-minimum-32-chars-2026",
                "GENERATE_SECURE_RANDOM_HEX_AT_LEAST_32_CHARACTERS_FOR_JWT_AND_AES256",
            }
            secret = self.jwt_secret_key.strip()
            if secret in example_secrets or len(secret) < 32:
                msg = "CRITICAL: JWT_SECRET_KEY is using the default placeholder or is under 32 characters in production."
                logger.critical(msg)
                warnings["jwt_secret_key"] = msg

            if self.auth_allow_anonymous_fallback:
                msg = "WARNING: auth_allow_anonymous_fallback is True in production. Production ignores the anonymous fallback."
                logger.warning(msg)
                warnings["auth_allow_anonymous_fallback"] = msg

            if not self.cookie_secure:
                msg = "WARNING: cookie_secure is False in production. Cookies should be marked Secure over HTTPS."
                logger.warning(msg)
                warnings["cookie_secure"] = msg

            if not self.cors_origins or not all(_is_https_origin(origin) for origin in self.cors_origins):
                msg = "CRITICAL: CORS_ALLOWED_ORIGINS must list explicit HTTPS origins in production."
                logger.critical(msg)
                warnings["cors_allowed_origins"] = msg

            if ("prospecting:prospecting@db" in self.database_url or
                "GENERATE_STRONG_DATABASE_PASSWORD_HERE" in self.database_url):
                msg = "SECURITY: Example database credentials detected in the production connection string."
                logger.warning(msg)
                warnings["database_url"] = msg

        return warnings


settings = Settings()
