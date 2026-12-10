"""Developer platform: scoped API key management."""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.auth.dependencies import TenantContext, get_tenant_context
from app.database import get_db
from app.developer import service
from app.developer.dependencies import require_api_key
from app.developer.schemas import ApiKeyCreate, ApiKeyCreatedOut, ApiKeyOut, ApiKeyRotate

router = APIRouter(prefix="/developer/api-keys", tags=["developer-api-keys"])


def _out(key) -> ApiKeyOut:
    return ApiKeyOut.model_validate(key)


@router.get("", response_model=list[ApiKeyOut])
def list_api_keys(
    tenant: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    return [_out(k) for k in service.list_keys(session, tenant.org_id)]


def _created_out(key, plaintext: str) -> ApiKeyCreatedOut:
    return ApiKeyCreatedOut(**_out(key).model_dump(), api_key=plaintext)


@router.post("", response_model=ApiKeyCreatedOut, status_code=status.HTTP_201_CREATED)
def create_api_key(
    payload: ApiKeyCreate,
    tenant: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    """Create a scoped API key. The plaintext key is returned exactly once."""
    key, plaintext = service.create_key(session, tenant.org_id, tenant.user_id, payload)
    return _created_out(key, plaintext)


@router.post("/{key_id}/rotate", response_model=ApiKeyCreatedOut)
def rotate_api_key(
    key_id: str,
    payload: ApiKeyRotate,
    tenant: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    """Issue a new secret for an existing key; the old secret stops working."""
    result = service.rotate_key(session, tenant.org_id, key_id, payload)
    if result is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "API key not found.")
    key, plaintext = result
    return _created_out(key, plaintext)


@router.delete("/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_api_key(
    key_id: str,
    tenant: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    if not service.revoke_key(session, tenant.org_id, key_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "API key not found.")


@router.get("/verify")
def verify_api_key(tenant: TenantContext = Depends(require_api_key())):
    """Introspection endpoint for API-key callers: returns org, role and scopes."""
    return {
        "organization_id": tenant.org_id,
        "organization_name": tenant.organization.name,
        "role": tenant.role,
        "scopes": getattr(tenant, "api_key_scopes", []),
        "api_key_id": getattr(tenant, "api_key_id", None),
    }
