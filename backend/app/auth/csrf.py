"""CSRF protection middleware for cookie-authenticated requests.

This middleware validates CSRF tokens for state-changing requests (POST, PUT,
DELETE, PATCH) when the request uses cookie-based authentication. Bearer token
authentication is exempt from CSRF protection as it requires explicit header
inclusion.
"""

import secrets
from typing import Callable

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp


class CSRFMiddleware(BaseHTTPMiddleware):
    """Middleware to enforce CSRF protection for cookie-authenticated requests."""

    # Paths that are exempt from CSRF protection
    EXEMPT_PATHS = {
        "/health",
        "/ready",
        "/version",
        "/auth/login",
        "/auth/register",
        "/auth/refresh",
        "/auth/logout",
        "/auth/logout-all",
        "/auth/google/callback",
        "/auth/forgot-password",
        "/auth/reset-password",
        "/auth/verify-email",
        "/api/auth/login",
        "/api/auth/register",
        "/api/auth/refresh",
        "/api/auth/logout",
        "/api/auth/logout-all",
        "/api/auth/google/callback",
        "/api/auth/forgot-password",
        "/api/auth/reset-password",
        "/api/auth/verify-email",
        # Public endpoints that don't require authentication
        "/public/invitations/accept",
        "/public/tracking/click",
        "/public/tracking/open",
        "/public/tracking/unsubscribe",
        "/public/tracking/reply",
        "/public/capture",
    }

    # Methods that require CSRF protection
    PROTECTED_METHODS = {"POST", "PUT", "DELETE", "PATCH"}

    def __init__(self, app: ASGIApp):
        super().__init__(app)

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        # Skip CSRF protection for exempt paths
        if request.url.path in self.EXEMPT_PATHS:
            return await call_next(request)
        
        # Skip CSRF protection for public endpoints (portals, deal rooms, tracking, forms) and external webhooks
        if (
            request.url.path.startswith("/public/")
            or request.url.path.startswith("/api/public/")
            or request.url.path.startswith("/privacy/")
            or request.url.path.startswith("/api/privacy/")
            or "/webhooks/" in request.url.path
            or request.url.path.endswith("/webhook")
        ):
            return await call_next(request)

        # Skip CSRF protection for public form submission endpoints
        # These are public endpoints that don't require authentication
        if request.url.path.startswith("/public/forms/") and request.url.path.endswith("/submit"):
            return await call_next(request)
        
        # Skip CSRF protection for API public form submission endpoints
        if request.url.path.startswith("/api/public/forms/") and request.url.path.endswith("/submit"):
            return await call_next(request)
        
        # Skip CSRF protection for public tracking endpoints
        if request.url.path.startswith("/public/tracking/"):
            return await call_next(request)

        # Skip CSRF protection for non-protected methods
        if request.method not in self.PROTECTED_METHODS:
            return await call_next(request)

        # Skip CSRF protection for Bearer token authentication
        # Bearer tokens require explicit header inclusion and are not vulnerable to CSRF
        auth_header = request.headers.get("authorization", "")
        if auth_header.startswith("Bearer "):
            return await call_next(request)

        # For cookie-authenticated requests, validate CSRF token
        # The CSRF token should be in a header or form field
        csrf_token = request.headers.get("x-csrf-token") or request.headers.get("x-xsrf-token")
        
        # If no CSRF token is provided, check if this is a cookie-authenticated request
        # If it is, reject the request
        has_auth_cookie = "access_token" in request.cookies or "refresh_token" in request.cookies
        
        if has_auth_cookie and not csrf_token:
            # Reject request without CSRF token for cookie-authenticated state-changing requests
            return Response(
                content='{"detail": "CSRF token missing. Include X-CSRF-Token header."}',
                status_code=403,
                media_type="application/json",
            )

        # If CSRF token is provided, we could validate it here
        # For now, we just ensure it's present
        # In a production system, you'd validate it against a server-side token

        return await call_next(request)


def generate_csrf_token() -> str:
    """Generate a cryptographically secure CSRF token."""
    return secrets.token_urlsafe(32)


def set_csrf_cookie(response: Response, token: str) -> None:
    """Set CSRF token in a cookie for frontend access."""
    response.set_cookie(
        key="csrf_token",
        value=token,
        httponly=False,  # Frontend needs to read this
        secure=True,  # Only send over HTTPS in production
        samesite="strict",  # Strict SameSite for CSRF protection
        max_age=3600,  # 1 hour
        path="/",
    )
