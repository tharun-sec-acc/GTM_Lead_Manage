"""Asterisk runtime provisioning.

Keeps the authoritative DB (TelephonySipTrunk / TelephonyExtension) in sync
with the Asterisk engine by regenerating PJSIP endpoint sections and dialplan
snippets into a shared config directory, then reloading via ARI and verifying
the endpoints actually exist.

Design choices:
- Whole-file regeneration is deterministic and idempotent; Asterisk reloads
  are config-only and do not drop active calls (``allow_reload`` transports,
  res_pjsip reload preserves dialogs).
- Host/user input is strictly validated — no arbitrary config injection.
- Verification queries ARI ``GET /ari/endpoints``; a trunk/extension is only
  marked ``active`` when the engine reports the endpoint.
"""
from __future__ import annotations

import logging
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.telephony.models import (
    TelephonyExtension,
    TelephonySipTrunk,
)

logger = logging.getLogger(__name__)

_SAFE_HOST = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9.\-]{0,251}$")
_SAFE_TOKEN = re.compile(r"^[a-zA-Z0-9_\-]{1,64}$")
_TRANSPORTS = {"udp", "tcp", "tls"}


def conf_dir() -> Path:
    return Path(os.getenv("ASTERISK_DYNAMIC_DIR", "/etc/asterisk/dynamic"))


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _safe_host(host: str) -> str:
    host = (host or "").strip()
    if not _SAFE_HOST.match(host):
        raise ValueError(f"Invalid SIP host: {host!r}")
    return host


def _safe_token(value: str, what: str) -> str:
    value = (value or "").strip()
    if not _SAFE_TOKEN.match(value):
        raise ValueError(f"Invalid {what}: {value!r}")
    return value


# ------------------------------------------------------------ conf builders
def trunk_endpoint_name(trunk_id: str) -> str:
    return f"trunk_ep_{trunk_id[:8]}"


def trunk_sections(trunk: TelephonySipTrunk, password: str | None) -> str:
    """Generate PJSIP endpoint/aor/auth(/registration/identify) for a trunk."""
    ep = trunk_endpoint_name(trunk.id)
    host = _safe_host(trunk.host)
    port = int(trunk.port or 5060)
    transport = (trunk.transport or "udp").lower()
    if transport not in _TRANSPORTS:
        raise ValueError(f"Invalid trunk transport: {transport}")
    username = _safe_token(trunk.username or ep, "SIP username")
    lines = [
        f"; trunk {trunk.id} ({trunk.name}) org={trunk.organization_id[:8]}",
        f"[{ep}]",
        "type=endpoint",
        f"transport=transport-{transport}",
        "context=from-pstn",
        "disallow=all",
        "allow=ulaw",
        "allow=alaw",
        "allow=opus",
        "direct_media=no",
        "rtp_symmetric=yes",
        "force_rport=yes",
        "rewrite_contact=yes",
        "send_pai=yes",
        f"from_user={username}",
        f"from_domain={host}",
        "callerid=InsightPilots",
    ]
    if trunk.caller_ids:
        lines.append(f"callerid=\"{trunk.name[:40]}\" <{trunk.caller_ids[0]}>")
    if trunk.max_channels:
        lines.append(f"max_channels={int(trunk.max_channels)}")
        lines.append(f"channel_limit={int(trunk.max_channels)}")
    lines += [
        "",
        f"[{ep}-aor]",
        "type=aor",
        f"contact=sip:{host}:{port}",
        "qualify_frequency=60",
        "",
        f"[{ep}-identify]",
        "type=identify",
        f"endpoint={ep}",
        f"match={host}",
        "",
    ]
    if trunk.auth_type == "register":
        if not password:
            raise ValueError("Register-auth trunk requires a password.")
        lines += [
            f"[{ep}-auth]",
            "type=auth",
            "auth_type=userpass",
            f"username={username}",
            f"password={password}",
            "",
            f"[{ep}-registration]",
            "type=registration",
            f"transport=transport-{transport}",
            f"outbound_auth={ep}-auth",
            f"server_uri=sip:{host}:{port}",
            f"client_uri=sip:{username}@{host}:{port}",
            "retry_interval=60",
            "forbidden_retry_interval=300",
            "",
        ]
    return "\n".join(lines)


def agent_sections(ext: TelephonyExtension, password: str) -> str:
    """Generate WebRTC endpoint/aor/auth for an agent extension."""
    ext_num = _safe_token(ext.extension, "extension")
    if not ext_num.isdigit():
        raise ValueError("Extension must be numeric.")
    user = _safe_token(ext.sip_username, "SIP username")
    name = (ext.display_name or ext_num)[:60].replace('"', "")
    return "\n".join([
        f"; agent extension {ext_num} user={ext.user_id[:8]}",
        f"[{ext_num}]",
        "type=endpoint",
        "transport=transport-wss",
        "context=from-webrtc",
        "disallow=all",
        "allow=opus",
        "allow=ulaw",
        "webrtc=yes",
        "dtls_auto_generate_cert=yes",
        "media_encryption=dtls",
        "media_use_received_transport=yes",
        "rtcp_mux=yes",
        "rewrite_contact=yes",
        "force_rport=yes",
        "timers=yes",
        "direct_media=no",
        "rtp_symmetric=yes",
        "callerid=\"" + name + "\" <" + ext_num + ">",
        "",
        f"[{ext_num}-aor]",
        "type=aor",
        "max_contacts=1",
        "remove_existing=yes",
        "qualify_frequency=30",
        "",
        f"[{ext_num}-auth]",
        "type=auth",
        "auth_type=userpass",
        f"username={user}",
        f"password={password}",
        "",
    ])


def outbound_dialplan(trunks: list[TelephonySipTrunk]) -> str:
    """Choose the first active synced trunk as the PSTN egress."""
    active = [t for t in trunks if t.is_active and t.sync_status == "active"]
    if not active:
        return ('[outbound-pstn]\n'
                'exten => _X.,1,NoOp(No active SIP trunk provisioned)\n'
                ' same => n,Hangup(34)\n')
    t = active[0]
    ep = trunk_endpoint_name(t.id)
    return "\n".join([
        "[outbound-pstn]",
        "exten => _X.,1,NoOp(PSTN outbound ${EXTEN} via " + ep + ")",
        " same => n,MixMonitor(/var/spool/asterisk/monitor/${UNIQUEID}.wav,b)",
        f" same => n,Dial(PJSIP/${{EXTEN}}@{ep},60)",
        " same => n,Hangup()",
        "",
    ])


def inbound_dialplan(extensions: list[TelephonyExtension]) -> str:
    """Ring all active agent extensions on inbound PSTN calls."""
    targets = "&".join(f"PJSIP/{e.extension}" for e in extensions
                      if e.is_active and e.sync_status == "active") or "PJSIP/1001"
    return "\n".join([
        "[inbound-route]",
        "exten => _X.,1,NoOp(Inbound PSTN ${EXTEN} from ${CALLERID(num)})",
        " same => n,MixMonitor(/var/spool/asterisk/monitor/${UNIQUEID}.wav,b)",
        f" same => n,Dial({targets},30)",
        " same => n,Hangup(19)",
        "",
    ])


def click2call_dialplan(trunks: list[TelephonySipTrunk]) -> str:
    """Backend-originated outbound calls: agent endpoint ↔ PSTN trunk.

    ARI originate rings the agent's WebRTC endpoint into this context; the
    dialplan then dials the validated destination via the active trunk.
    FROM_NUMBER/TO_NUMBER channel variables are set by the adapter from the
    authorized CallRecord — browsers cannot inject them.
    """
    active = [t for t in trunks if t.is_active and t.sync_status == "active"]
    if not active:
        dial = "Dial(PJSIP/${TO_NUMBER},5)"  # will fail; no egress
        comment = "; no active trunk — calls will fail"
    else:
        ep = trunk_endpoint_name(active[0].id)
        dial = f"Dial(PJSIP/${{TO_NUMBER}}@{ep},60)"
        comment = f"; egress via {ep}"
    return "\n".join([
        "[click2call]",
        comment,
        "exten => outbound,1,NoOp(Click2call to ${TO_NUMBER} from ${FROM_NUMBER})",
        " same => n,Set(CALLERID(num)=${FROM_NUMBER})",
        " same => n,MixMonitor(/var/spool/asterisk/monitor/${UNIQUEID}.wav,b)",
        f" same => n,{dial}",
        " same => n,Hangup()",
        "",
    ])


def transfer_dialplan() -> str:
    """Context used by AMI blind transfer — internal exts or PSTN trunk.

    Kept in the generated file so transfers always flow through the same
    policy-checked egress as normal dialing.
    """
    return "\n".join([
        "[transfer-dial]",
        "; Blind-transfer target: 4-digit internal extension or E.164 number.",
        "exten => _XXXX,1,NoOp(Transfer to internal ${EXTEN})",
        " same => n,Dial(PJSIP/${EXTEN},30)",
        " same => n,Hangup()",
        "exten => _X.,1,Goto(outbound-pstn,${EXTEN},1)",
        "",
    ])


# ------------------------------------------------------------------ sync --
def _atomic_write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".tmp-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(content)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _ari_request(method: str, path: str, *, params: dict | None = None) -> Any:
    """Minimal ARI call using env-provided credentials (server-side only)."""
    import base64
    import httpx
    base = os.getenv("ASTERISK_ARI_URL", "http://asterisk:8088").rstrip("/")
    user = os.getenv("ASTERISK_ARI_USERNAME", "insightpilots")
    password = os.getenv("ASTERISK_ARI_PASSWORD", "")
    if not password:
        raise RuntimeError("ASTERISK_ARI_PASSWORD not configured")
    auth = "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()
    resp = httpx.request(method, f"{base}{path}", params=params,
                         headers={"Authorization": auth}, timeout=10.0)
    if resp.status_code >= 400:
        raise RuntimeError(f"ARI {method} {path} -> {resp.status_code}: {resp.text[:200]}")
    return resp.json() if resp.content else {}


def reload_engine() -> None:
    """Reload PJSIP + dialplan config via AMI ``Reload``.

    ``core reload`` semantics: configuration is re-read without dropping
    active calls or RTP streams.
    """
    from app.telephony import ami
    for module in ("res_pjsip", "res_pjsip_authenticator_digest", "pbx_config"):
        try:
            ami.command({"Action": "Reload", "Module": module})
        except Exception as exc:
            logger.warning("AMI reload %s failed: %s", module, exc)


def engine_endpoints() -> set[str]:
    """Return endpoint resource names currently loaded in Asterisk."""
    try:
        eps = _ari_request("GET", "/ari/endpoints")
    except Exception:
        return set()
    out = set()
    for ep in eps or []:
        # ARI returns {"technology": "PJSIP", "resource": "<name>"} —
        # resource may also appear as "PJSIP/<name>" on some versions.
        res = str(ep.get("resource") or "")
        if res:
            out.add(res.split("/", 1)[-1] if "/" in res else res)
    return out


def _decrypt(blob: bytes | None) -> str | None:
    if not blob:
        return None
    from app.auth.security import decrypt_token
    try:
        return decrypt_token(blob)
    except Exception:
        return None


def regenerate_all(db: Session) -> dict[str, Any]:
    """Rewrite all dynamic conf files from DB state. Returns stats."""
    trunks = list(db.scalars(select(TelephonySipTrunk)))
    extensions = list(db.scalars(select(TelephonyExtension)))

    pjsip_parts: list[str] = []
    for t in trunks:
        if not t.is_active:
            continue
        try:
            pjsip_parts.append(trunk_sections(t, _decrypt(t.password_encrypted)))
        except ValueError as exc:
            logger.warning("Skipping invalid trunk %s: %s", t.id, exc)
            continue
    for e in extensions:
        if not e.is_active:
            continue
        try:
            pjsip_parts.append(agent_sections(e, _decrypt(e.password_encrypted) or ""))
        except ValueError as exc:
            logger.warning("Skipping invalid extension %s: %s", e.id, exc)
            continue

    dial_parts = [outbound_dialplan(trunks), inbound_dialplan(extensions),
                  transfer_dialplan(), click2call_dialplan(trunks)]

    d = conf_dir()
    _atomic_write(d / "pjsip_dynamic.conf", "\n".join(pjsip_parts) + "\n")
    _atomic_write(d / "extensions_custom.conf", "\n".join(dial_parts))
    return {"trunks": len(trunks), "extensions": len(extensions)}


def sync_trunk(db: Session, trunk: TelephonySipTrunk) -> TelephonySipTrunk:
    """Provision one trunk end-to-end and verify engine state."""
    trunk.sync_status = "synchronizing"
    trunk.sync_error = None
    db.commit()
    try:
        regenerate_all(db)
        reload_engine()
        ep = trunk_endpoint_name(trunk.id)
        if not trunk.is_active:
            trunk.sync_status = "disabled"
        elif ep in engine_endpoints():
            trunk.sync_status = "active"
        else:
            # Endpoint may legitimately be absent if host unreachable at
            # qualify time — ARI endpoints lists configured endpoints
            # regardless of reachability, so absence means config failure.
            trunk.sync_status = "failed"
            trunk.sync_error = "endpoint not present after reload"
        trunk.last_sync_at = _now()
        db.commit()
    except Exception as exc:
        trunk.sync_status = "failed"
        trunk.sync_error = str(exc)[:300]
        trunk.last_sync_at = _now()
        db.commit()
        logger.exception("Trunk sync failed for %s", trunk.id)
    return trunk


def sync_extension(db: Session, ext: TelephonyExtension) -> TelephonyExtension:
    ext.sync_status = "synchronizing"
    db.commit()
    try:
        regenerate_all(db)
        reload_engine()
        if not ext.is_active:
            ext.sync_status = "disabled"
        elif ext.extension in engine_endpoints():
            ext.sync_status = "active"
            ext.last_sync_at = _now()
        else:
            ext.sync_status = "failed"
        db.commit()
    except Exception as exc:
        ext.sync_status = "failed"
        db.commit()
        logger.exception("Extension sync failed for %s", ext.id)
    return ext


def provision_extension(db: Session, org_id: str, user_id: str,
                        display_name: str | None = None) -> TelephonyExtension:
    """Get-or-create the agent's SIP endpoint and sync it to Asterisk."""
    from app.auth.security import encrypt_token
    import secrets

    ext = db.scalar(select(TelephonyExtension).where(
        TelephonyExtension.organization_id == org_id,
        TelephonyExtension.user_id == user_id))
    if ext:
        return sync_extension(db, ext)

    # Allocate next free 4-digit extension globally (engine-wide namespace).
    used = {int(r[0]) for r in db.execute(
        select(TelephonyExtension.extension))}
    number = 1000
    while number in used or number > 9999:
        number += 1
    if number > 9999:
        raise ValueError("No free extensions remaining.")

    ext = TelephonyExtension(
        organization_id=org_id,
        user_id=user_id,
        extension=str(number),
        sip_username=f"u_{org_id[:8]}_{secrets.token_hex(4)}",
        password_encrypted=encrypt_token(secrets.token_urlsafe(24)),
        display_name=display_name,
    )
    db.add(ext)
    db.commit()
    db.refresh(ext)
    return sync_extension(db, ext)


def reconcile(db: Session) -> dict[str, int]:
    """Compare DB intent vs engine state; mark drifted trunks/extensions."""
    loaded = engine_endpoints()
    stats = {"checked": 0, "drifted": 0}
    trunks = list(db.scalars(select(TelephonySipTrunk)))
    exts = list(db.scalars(select(TelephonyExtension)))
    for t in trunks:
        if not t.is_active:
            continue
        stats["checked"] += 1
        ep = trunk_endpoint_name(t.id)
        if ep not in loaded and t.sync_status == "active":
            t.sync_status = "failed"
            t.sync_error = "configuration drift: endpoint missing from engine"
            stats["drifted"] += 1
    for e in exts:
        if not e.is_active:
            continue
        stats["checked"] += 1
        if e.extension not in loaded and e.sync_status == "active":
            e.sync_status = "failed"
            stats["drifted"] += 1
    db.commit()
    return stats
