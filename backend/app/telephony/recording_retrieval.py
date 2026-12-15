"""Authenticated retrieval of carrier-hosted call recordings.

Carrier recording URLs are never trusted as public or permanent. Retrieval:

* uses only the URL stored on the tenant's CallRecord by a verified webhook;
* accepts only HTTPS URLs on a fixed provider host allowlist;
* resolves the host and rejects private, loopback, link-local and reserved
  destinations (SSRF guard) and blocks redirects;
* sends provider credentials from the tenant credential vault;
* enforces timeouts and a maximum file size;
* validates the audio container by magic bytes;
* stores the file under the tenant's recording directory with a SHA-256
  checksum and records an audit entry.

All operations are scoped by organization and are idempotent.
"""
from __future__ import annotations

import base64
import hashlib
import ipaddress
import logging
import os
import socket
import uuid
from pathlib import Path
from urllib.parse import urlparse

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.models import AuditLog
from app.telephony import recording_pipeline
from app.telephony.models import CallRecord, now

logger = logging.getLogger(__name__)

MAX_RECORDING_BYTES = 50 * 1024 * 1024  # 50 MB
CONNECT_TIMEOUT_SECONDS = 5.0
READ_TIMEOUT_SECONDS = 30.0
TOTAL_TIMEOUT_SECONDS = 120.0
MIN_RECORDING_BYTES = 100

PROVIDER_RECORDING_HOSTS: dict[str, tuple[str, ...]] = {
    "twilio": ("api.twilio.com", "media.twilio.com"),
    "vonage": ("api.nexmo.com", "api.vonage.com"),
    "telnyx": ("api.telnyx.com", "storage.telnyx.com"),
}

AUDIO_TYPES: tuple[tuple[bytes, str, str], ...] = (
    (b"RIFF", ".wav", "audio/wav"),
    (b"OggS", ".ogg", "audio/ogg"),
    (b"fLaC", ".flac", "audio/flac"),
    (b"ID3", ".mp3", "audio/mpeg"),
    (b"\x1aE\xdf\xa3", ".webm", "audio/webm"),
)

MIME_BY_SUFFIX = {
    ".wav": "audio/wav",
    ".mp3": "audio/mpeg",
    ".ogg": "audio/ogg",
    ".flac": "audio/flac",
    ".m4a": "audio/mp4",
    ".mp4": "audio/mp4",
    ".webm": "audio/webm",
    ".amr": "audio/amr",
}


class RecordingRetrievalError(RuntimeError):
    """A recording could not be retrieved safely."""

    def __init__(self, message: str, *, code: str = "recording_error",
                 http_status: int = 400):
        super().__init__(message)
        self.code = code
        self.http_status = http_status


def _audit(db: Session, org_id: str, actor_id: str | None, action: str,
           call_id: str, details: dict | None = None) -> None:
    db.add(AuditLog(
        organization_id=org_id,
        user_id=actor_id,
        action=action,
        resource_type="call_recording",
        resource_id=call_id,
        details=details or {},
    ))


def _host_allowed(host: str, provider: str) -> bool:
    allowed = PROVIDER_RECORDING_HOSTS.get(provider)
    if not allowed:
        return False
    for domain in allowed:
        if host == domain or host.endswith("." + domain):
            return True
    return False


def _resolve_host_ips(host: str) -> set[str]:
    """Resolve a hostname. Tests monkeypatch this function."""
    infos = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    return {str(info[4][0]) for info in infos}


def _ip_is_public(value: str) -> bool:
    try:
        addr = ipaddress.ip_address(value)
    except ValueError:
        return False
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped:
        addr = addr.ipv4_mapped
    return (
        addr.is_global
        and not addr.is_private
        and not addr.is_loopback
        and not addr.is_link_local
        and not addr.is_reserved
        and not addr.is_multicast
        and not addr.is_unspecified
    )


def validate_recording_url(url: str, provider: str) -> str:
    """Validate scheme, host allowlist and resolved destination addresses."""
    if not url or not isinstance(url, str):
        raise RecordingRetrievalError("This call has no provider recording URL.",
                                      code="missing_recording_url", http_status=404)
    parsed = urlparse(url.strip())
    if parsed.scheme != "https":
        raise RecordingRetrievalError("Recording URLs must use HTTPS.",
                                      code="invalid_recording_url")
    if parsed.username or parsed.password:
        raise RecordingRetrievalError("Recording URLs must not contain credentials.",
                                      code="invalid_recording_url")
    if parsed.port not in (None, 443):
        raise RecordingRetrievalError("Recording URLs must use the HTTPS port.",
                                      code="invalid_recording_url")
    host = (parsed.hostname or "").lower().rstrip(".")
    if not host or not _host_allowed(host, provider):
        raise RecordingRetrievalError(
            f"Recording host is not an allowed {provider} host.",
            code="host_not_allowed", http_status=400,
        )
    # IP literals are rejected outright; provider hosts are DNS names.
    try:
        ipaddress.ip_address(host)
        raise RecordingRetrievalError("Recording URL host must be a DNS name.",
                                      code="host_not_allowed")
    except ValueError:
        pass
    try:
        addresses = _resolve_host_ips(host)
    except OSError as exc:
        raise RecordingRetrievalError("Recording host could not be resolved.",
                                      code="dns_failed", http_status=502) from exc
    if not addresses:
        raise RecordingRetrievalError("Recording host returned no addresses.",
                                      code="dns_failed", http_status=502)
    if not all(_ip_is_public(ip) for ip in addresses):
        raise RecordingRetrievalError(
            "Recording host resolves to a private or reserved address.",
            code="private_destination",
        )
    return url.strip()


def _twilio_download_url(stored_url: str, account_sid: str) -> tuple[str, str]:
    """Return (download_url, expected_account_sid) for Twilio.

    Our normalized webhook URL points at the Recording JSON resource. Media is
    served at the same path with a .wav extension under Basic auth.
    """
    parsed = urlparse(stored_url)
    path = parsed.path
    marker = "/Recordings/"
    if "/Accounts/" not in path or marker not in path:
        raise RecordingRetrievalError("Twilio recording URL is not in the expected account path.",
                                      code="ownership_check_failed", http_status=403)
    try:
        url_account = path.split("/Accounts/", 1)[1].split("/", 1)[0]
    except IndexError as exc:
        raise RecordingRetrievalError("Twilio recording URL has no account id.",
                                      code="ownership_check_failed", http_status=403) from exc
    if not account_sid or url_account != account_sid:
        raise RecordingRetrievalError(
            "Twilio recording does not belong to the connected account.",
            code="ownership_check_failed", http_status=403,
        )
    if path.endswith(".json"):
        path = path[:-5] + ".wav"
    elif not path.lower().endswith((".wav", ".mp3")):
        path = path + ".wav"
    download = parsed._replace(path=path, query="", fragment="").geturl()
    return download, url_account


def _auth_headers(provider: str, creds: dict, stored_url: str) -> tuple[dict, str]:
    """Build download URL + auth headers. Raises when credentials are missing."""
    if provider == "twilio":
        account_sid = str(creds.get("account_sid") or "").strip()
        auth_token = str(creds.get("auth_token") or "").strip()
        api_key = str(creds.get("api_key_sid") or "").strip()
        api_secret = str(creds.get("api_key_secret") or "").strip()
        if not account_sid:
            raise RecordingRetrievalError("Twilio account_sid is not configured.",
                                          code="provider_credentials_missing", http_status=409)
        download_url, _ = _twilio_download_url(stored_url, account_sid)
        if api_key and api_secret:
            token = base64.b64encode(f"{api_key}:{api_secret}".encode()).decode()
        elif auth_token:
            token = base64.b64encode(f"{account_sid}:{auth_token}".encode()).decode()
        else:
            raise RecordingRetrievalError("Twilio auth token is not configured.",
                                          code="provider_credentials_missing", http_status=409)
        return download_url, {"Authorization": f"Basic {token}"}

    if provider == "vonage":
        api_key = str(creds.get("api_key") or "").strip()
        api_secret = str(creds.get("api_secret") or "").strip()
        access_token = str(creds.get("access_token") or creds.get("jwt") or "").strip()
        if api_key and api_secret:
            token = base64.b64encode(f"{api_key}:{api_secret}".encode()).decode()
            return stored_url, {"Authorization": f"Basic {token}"}
        if access_token:
            return stored_url, {"Authorization": f"Bearer {access_token}"}
        raise RecordingRetrievalError("Vonage API credentials are not configured.",
                                      code="provider_credentials_missing", http_status=409)

    if provider == "telnyx":
        api_key = str(creds.get("api_key") or "").strip()
        if not api_key:
            raise RecordingRetrievalError("Telnyx API key is not configured.",
                                          code="provider_credentials_missing", http_status=409)
        return stored_url, {"Authorization": f"Bearer {api_key}"}

    raise RecordingRetrievalError(f"Recording retrieval is not supported for '{provider}'.",
                                  code="provider_not_supported", http_status=400)


def detect_audio_type(head: bytes) -> tuple[str, str] | None:
    """Return (extension, mime) when the leading bytes are a known audio container."""
    if len(head) < 12:
        return None
    if head[:4] == b"RIFF" and head[8:12] == b"WAVE":
        return ".wav", "audio/wav"
    if head[:4] == b"OggS":
        return ".ogg", "audio/ogg"
    if head[:4] == b"fLaC":
        return ".flac", "audio/flac"
    if head[:3] == b"ID3" or (head[0] == 0xFF and head[1] in (0xFB, 0xF3, 0xF2, 0xFA)):
        return ".mp3", "audio/mpeg"
    if head[4:8] == b"ftyp":
        return ".m4a", "audio/mp4"
    if head[:4] == b"\x1aE\xdf\xa3":
        return ".webm", "audio/webm"
    if head[:6] in (b"#!AMR\n", b"#!AMR-W"):
        return ".amr", "audio/amr"
    return None


def _org_dir(org_id: str) -> Path:
    # Guard against path traversal from unexpected ids.
    safe_org = os.path.basename(org_id)
    return recording_pipeline.recordings_root() / safe_org


def _target_path(org_id: str, call_id: str, suffix: str) -> Path:
    safe_call = os.path.basename(call_id)
    return _org_dir(org_id) / f"{safe_call}{suffix}"


def _remove_local_file(call: CallRecord) -> bool:
    """Delete a stored file only if it lives inside this tenant's directory."""
    if not call.recording_path:
        return False
    path = Path(call.recording_path)
    expected = _org_dir(call.organization_id)
    try:
        path.resolve().relative_to(expected.resolve())
    except (ValueError, OSError):
        logger.warning("Refusing to delete recording outside tenant dir: %s", path)
        return False
    try:
        if path.exists():
            path.unlink()
        return True
    except OSError:
        logger.warning("Could not delete recording file %s", path, exc_info=True)
        return False


def _load_credentials(db: Session, org_id: str, provider: str) -> dict:
    from app.tenant_integrations.service import get_tenant_credential

    try:
        creds = get_tenant_credential(db, org_id, provider) or {}
    except Exception as exc:  # pragma: no cover - defensive
        logger.warning("Could not load %s credentials: %s", provider, exc)
        creds = {}
    return creds if isinstance(creds, dict) else {}


def retrieve_provider_recording(
    db: Session,
    org_id: str,
    call_id: str,
    *,
    actor_id: str | None = None,
    client: httpx.Client | None = None,
) -> dict:
    """Download and store a provider recording for one tenant call."""
    call = db.scalar(select(CallRecord).where(
        CallRecord.id == call_id,
        CallRecord.organization_id == org_id,
    ))
    if call is None:
        raise RecordingRetrievalError("Call not found.", code="not_found", http_status=404)

    provider = (call.provider or "").lower()
    if provider == "asterisk":
        if recording_pipeline.store_asterisk_recording(db, call):
            _audit(db, org_id, actor_id, "call_recording_retrieved", call.id,
                   {"provider": "asterisk", "source": "monitor"})
            db.commit()
            return _recording_payload(call, already_stored=False)
        raise RecordingRetrievalError("No Asterisk recording file is available yet.",
                                      code="recording_not_ready", http_status=404)

    if provider not in PROVIDER_RECORDING_HOSTS:
        raise RecordingRetrievalError(
            f"Recording retrieval is not supported for provider '{provider or 'unknown'}'.",
            code="provider_not_supported", http_status=400,
        )

    existing = recording_pipeline.recording_file_for_call(call)
    if existing is not None and call.recording_status == "stored" and call.recording_checksum:
        return _recording_payload(call, already_stored=True)

    source_url = call.recording_url or ""
    if not source_url:
        raise RecordingRetrievalError("This call has no provider recording URL.",
                                      code="missing_recording_url", http_status=404)

    # 1) SSRF / host / destination validation on the stored provider URL.
    validate_recording_url(source_url, provider)

    # 2) Authenticate with tenant credentials and enforce ownership.
    creds = _load_credentials(db, org_id, provider)
    download_url, headers = _auth_headers(provider, creds, source_url)
    # Download URL is derived from the validated URL; validate again.
    validate_recording_url(download_url, provider)

    dest_dir = _org_dir(org_id)
    dest_dir.mkdir(parents=True, exist_ok=True)
    tmp_path = dest_dir / f".{os.path.basename(call_id)}.{uuid.uuid4().hex}.part"

    call.recording_status = "downloading"
    db.flush()

    hasher = hashlib.sha256()
    size = 0
    head = b""
    audio_type: tuple[str, str] | None = None
    client_owned = client is None
    http_client = client or httpx.Client(
        timeout=httpx.Timeout(READ_TIMEOUT_SECONDS, connect=CONNECT_TIMEOUT_SECONDS),
        follow_redirects=False,
    )
    try:
        with http_client.stream("GET", download_url, headers=headers) as response:
            if 300 <= response.status_code < 400:
                raise RecordingRetrievalError(
                    "Provider recording redirected to another location; redirects are not followed.",
                    code="redirect_blocked", http_status=502,
                )
            if response.status_code in (401, 403):
                raise RecordingRetrievalError(
                    "Provider rejected the recording credentials.",
                    code="provider_auth_failed", http_status=502,
                )
            if response.status_code >= 400:
                raise RecordingRetrievalError(
                    f"Provider returned HTTP {response.status_code} for the recording.",
                    code="provider_error", http_status=502,
                )
            with open(tmp_path, "wb") as handle:
                for chunk in response.iter_bytes(64 * 1024):
                    if not chunk:
                        continue
                    size += len(chunk)
                    if size > MAX_RECORDING_BYTES:
                        raise RecordingRetrievalError(
                            "Recording exceeds the maximum allowed size.",
                            code="recording_too_large", http_status=413,
                        )
                    if len(head) < 16:
                        head = (head + chunk)[:16]
                        if len(head) >= 12:
                            audio_type = detect_audio_type(head)
                    hasher.update(chunk)
                    handle.write(chunk)
    except httpx.TimeoutException as exc:
        raise RecordingRetrievalError("Provider recording download timed out.",
                                      code="timeout", http_status=504) from exc
    except httpx.HTTPError as exc:
        raise RecordingRetrievalError(f"Provider recording download failed: {exc}",
                                      code="download_failed", http_status=502) from exc
    finally:
        if client_owned:
            http_client.close()
        if tmp_path.exists():
            # Only cleanup on failure; on success it is renamed below.
            pass

    try:
        if size < MIN_RECORDING_BYTES:
            raise RecordingRetrievalError("Recording file is empty or truncated.",
                                          code="invalid_media")
        if audio_type is None:
            audio_type = detect_audio_type(open(tmp_path, "rb").read(16))
        if audio_type is None:
            raise RecordingRetrievalError(
                "Downloaded file is not a supported audio recording.",
                code="invalid_media",
            )
        suffix, _mime = audio_type
        final_path = _target_path(org_id, call.id, suffix)
        os.replace(tmp_path, final_path)
        previous = call.recording_path
        if previous and Path(previous) != final_path:
            old = Path(previous)
            try:
                old.resolve().relative_to(dest_dir.resolve())
                if old.exists():
                    old.unlink()
            except (ValueError, OSError):
                pass
        checksum = hasher.hexdigest()
        call.recording_path = str(final_path)
        call.recording_checksum = checksum
        call.recording_original_url = source_url[:1024]
        call.recording_retrieved_at = now()
        call.recording_deleted_at = None
        call.recording_status = "stored"
        call.recording_url = f"/telephony/calls/{call.id}/recording/file"
        _audit(db, org_id, actor_id, "call_recording_retrieved", call.id,
               {"provider": provider, "size_bytes": size, "sha256": checksum})
        db.commit()
        db.refresh(call)
        return _recording_payload(call, already_stored=False)
    except Exception:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
        call.recording_status = "failed"
        db.commit()
        raise


def _recording_payload(call: CallRecord, *, already_stored: bool) -> dict:
    return {
        "call_id": call.id,
        "provider": call.provider,
        "recording_status": call.recording_status,
        "recording_url": call.recording_url,
        "checksum_sha256": call.recording_checksum,
        "already_stored": already_stored,
        "retrieved_at": call.recording_retrieved_at.isoformat() if call.recording_retrieved_at else None,
    }


def delete_call_recording(
    db: Session, org_id: str, call_id: str, *, actor_id: str | None = None
) -> dict:
    call = db.scalar(select(CallRecord).where(
        CallRecord.id == call_id,
        CallRecord.organization_id == org_id,
    ))
    if call is None:
        raise RecordingRetrievalError("Call not found.", code="not_found", http_status=404)
    removed = _remove_local_file(call)
    call.recording_path = None
    call.recording_checksum = None
    call.recording_url = None
    call.recording_status = "deleted"
    call.recording_deleted_at = now()
    _audit(db, org_id, actor_id, "call_recording_deleted", call.id,
           {"provider": call.provider, "file_removed": removed})
    db.commit()
    return {"call_id": call.id, "deleted": True, "file_removed": removed}


def purge_expired_recordings(
    db: Session, org_id: str, older_than_days: int, *, actor_id: str | None = None
) -> dict:
    """Retention cleanup: remove stored recordings older than the cutoff."""
    from datetime import timedelta, timezone

    if older_than_days < 0:
        raise RecordingRetrievalError("older_than_days must be zero or positive.",
                                      code="invalid_retention")
    cutoff = now() - timedelta(days=older_than_days)
    calls = db.scalars(select(CallRecord).where(
        CallRecord.organization_id == org_id,
        CallRecord.recording_path.is_not(None),
    )).all()
    purged = 0
    for call in calls:
        stamp = call.ended_at or call.created_at
        if stamp is None:
            continue
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=timezone.utc)
        if stamp > cutoff:
            continue
        removed = _remove_local_file(call)
        call.recording_path = None
        call.recording_checksum = None
        call.recording_url = None
        call.recording_status = "deleted"
        call.recording_deleted_at = now()
        purged += 1
        _audit(db, org_id, actor_id, "call_recording_purged", call.id,
               {"file_removed": removed, "older_than_days": older_than_days})
    db.commit()
    return {"purged": purged, "older_than_days": older_than_days}
