"""Business logic for scoped developer API keys."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.models import Organization
from app.auth.dependencies import TenantContext
from app.developer.models import DeveloperApiKey, generate_api_key, hash_api_key, now
from app.developer.schemas import ApiKeyCreate, ApiKeyRotate

# Scope suffix → minimum TenantContext role granted to API-key callers.
_SCOPE_ROLE = {"admin": "admin", "write": "rep", "read": "read_only"}


def _role_for_scopes(scopes: list[str]) -> str:
    actions = {s.split(":", 1)[1] for s in scopes if ":" in s}
    if "admin" in actions:
        return "admin"
    if "write" in actions:
        return "rep"
    return "read_only"


def _expiry(days: int | None) -> datetime | None:
    if days is None:
        return None
    return now() + timedelta(days=days)


def create_key(session: Session, org_id: str, user_id: str | None, payload: ApiKeyCreate) -> tuple[DeveloperApiKey, str]:
    plaintext, key_hash, prefix = generate_api_key()
    key = DeveloperApiKey(
        organization_id=org_id,
        name=payload.name.strip(),
        key_prefix=prefix,
        key_hash=key_hash,
        scopes=payload.scopes,
        created_by=user_id,
        expires_at=_expiry(payload.expires_in_days),
    )
    session.add(key)
    session.commit()
    session.refresh(key)
    return key, plaintext


def rotate_key(session: Session, org_id: str, key_id: str, payload: ApiKeyRotate) -> tuple[DeveloperApiKey, str] | None:
    key = session.scalar(
        select(DeveloperApiKey).where(
            DeveloperApiKey.id == key_id,
            DeveloperApiKey.organization_id == org_id,
        )
    )
    if key is None:
        return None
    plaintext, key_hash, prefix = generate_api_key()
    key.key_hash = key_hash
    key.key_prefix = prefix
    key.revoked_at = None
    if payload.expires_in_days is not None:
        key.expires_at = _expiry(payload.expires_in_days)
    session.commit()
    session.refresh(key)
    return key, plaintext


def list_keys(session: Session, org_id: str) -> list[DeveloperApiKey]:
    return list(
        session.scalars(
            select(DeveloperApiKey)
            .where(DeveloperApiKey.organization_id == org_id)
            .order_by(DeveloperApiKey.created_at.desc())
        ).all()
    )


def revoke_key(session: Session, org_id: str, key_id: str) -> bool:
    key = session.scalar(
        select(DeveloperApiKey).where(
            DeveloperApiKey.id == key_id,
            DeveloperApiKey.organization_id == org_id,
        )
    )
    if key is None:
        return False
    key.revoked_at = now()
    session.commit()
    return True


def authenticate_api_key(session: Session, plaintext: str) -> DeveloperApiKey | None:
    """Resolve a plaintext key to its record; updates last_used_at."""
    if not plaintext.startswith("ipk_"):
        return None
    key = session.scalar(select(DeveloperApiKey).where(DeveloperApiKey.key_hash == hash_api_key(plaintext)))
    if key is None or not key.is_active:
        return None
    key.last_used_at = now()
    key.request_count = (key.request_count or 0) + 1
    session.commit()
    return key


def api_key_context(session: Session, key: DeveloperApiKey) -> TenantContext:
    """Build a TenantContext for an API-key caller.

    The key's scopes map to a conservative role; ``api_key`` and ``scopes``
    are attached so endpoints can enforce fine-grained permissions.
    """
    org = session.get(Organization, key.organization_id)
    if org is None:
        raise ValueError("API key references a missing organization.")
    ctx = TenantContext(user=None, organization=org, member=None)
    ctx.role = _role_for_scopes(list(key.scopes or []))
    ctx.api_key_id = key.id
    ctx.api_key_scopes = list(key.scopes or [])
    return ctx
