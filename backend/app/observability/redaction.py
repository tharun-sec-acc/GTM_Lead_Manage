"""Attribute redaction for telemetry.

Defense-in-depth: instrumentation code should never attach sensitive values,
but this module provides a final allowlist/denylist pass so a careless call
site cannot leak credentials, tokens, PII or payment data into spans,
metrics or logs.

The denylist is matched case-insensitively against attribute *keys* (exact
match or ``key`` ending with the sensitive suffix). Values are replaced with
the literal ``"[redacted]"`` rather than dropped so the attribute shape stays
inspectable.
"""
from __future__ import annotations

REDACTED = "[redacted]"

# Keys that must never leave the process in telemetry.
_DENY_KEYS = {
    # credentials / auth
    "password", "passwd", "secret", "api_key", "apikey", "access_token",
    "refresh_token", "id_token", "authorization", "auth_token", "bearer",
    "private_key", "client_secret", "app_password", "session_token",
    "cookie", "set-cookie", "jwt", "otp", "verification_token",
    "webhook_secret", "signing_secret", "credentials", "credential",
    # personal data
    "email", "email_address", "phone", "phone_number", "mobile",
    "first_name", "last_name", "full_name", "address", "aadhaar",
    "pan_number", "gstin", "bank_account", "ifsc", "card_number",
    "cvv", "card_cvv", "expiry", "up_i", "upi",
    # content payloads
    "body", "message_body", "raw_body", "payload", "request_body",
    "response_body", "prompt", "completion", "messages", "content",
    "html", "text_content", "transcript", "recording_url",
    # identifiers that must stay in traces/logs only, never metrics
    "trace_id", "span_id",  # handled by the SDK itself; never set manually
}

# Key suffixes that imply sensitivity (e.g. ``x_api_key``, ``smtp_password``).
_DENY_SUFFIXES = (
    "_password", "_secret", "_token", "_api_key", "_apikey",
    "_authorization", "_cookie", "_ssn", "_email", "_phone",
)


def is_sensitive_key(key: str) -> bool:
    k = key.strip().lower()
    if k in _DENY_KEYS:
        return True
    return any(k.endswith(suffix) for suffix in _DENY_SUFFIXES)


def sanitize_attributes(attributes: dict) -> dict:
    """Return a copy of ``attributes`` with sensitive values redacted."""
    if not attributes:
        return {}
    clean: dict = {}
    for key, value in attributes.items():
        if not isinstance(key, str):
            continue
        clean[key] = REDACTED if is_sensitive_key(key) else value
    return clean


def sanitize_url(url: str) -> str:
    """Strip query string and fragment — tokens commonly live there."""
    if not url:
        return url
    cut = min(
        (i for i in (url.find("?"), url.find("#")) if i != -1),
        default=len(url),
    )
    return url[:cut]
