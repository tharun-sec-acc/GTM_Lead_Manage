"""FastAPI dependencies for scoped API-key authentication."""
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.auth.dependencies import TenantContext
from app.database import get_db
from app.developer import service

optional_bearer = HTTPBearer(auto_error=False)


def extract_api_key(
    request: Request,
    auth: HTTPAuthorizationCredentials | None = Depends(optional_bearer),
) -> str | None:
    """Pull an ``ipk_…`` key from Bearer header, ``X-API-Key`` or query param."""
    if auth and auth.credentials and auth.credentials.startswith("ipk_"):
        return auth.credentials
    header_key = request.headers.get("x-api-key")
    if header_key and header_key.startswith("ipk_"):
        return header_key.strip()
    query_key = request.query_params.get("api_key")
    if query_key and query_key.startswith("ipk_"):
        return query_key.strip()
    return None


def require_api_key(required_scope: str | None = None):
    """Dependency factory: authenticate a scoped API key and enforce a scope.

    Usage::

        @router.get("/leads", dependencies=[Depends(require_api_key("leads:read"))])
        def list_leads(...): ...
    """

    def dependency(
        request: Request,
        session: Session = Depends(get_db),
        plaintext: str | None = Depends(extract_api_key),
    ) -> TenantContext:
        if not plaintext:
            raise HTTPException(
                status.HTTP_401_UNAUTHORIZED,
                "A valid API key is required (Bearer ipk_… or X-API-Key header).",
            )
        key = service.authenticate_api_key(session, plaintext)
        if key is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid, expired or revoked API key.")
        if required_scope and required_scope not in (key.scopes or []):
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                f"API key lacks required scope '{required_scope}'.",
            )
        return service.api_key_context(session, key)

    return dependency
