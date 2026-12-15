import logging
import re
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.dependencies import TenantContext, get_current_user, get_tenant_context, optional_bearer
from app.auth.models import (
    AuditLog,
    EmailVerificationToken,
    Organization,
    OrganizationInvitation,
    OrganizationMember,
    PasswordResetToken,
    RevokedToken,
    User,
    now,
)
from app.auth.email_delivery import VERIFICATION_TOKEN_TTL_HOURS, send_verification_email
from app.auth.schemas import (
    ChangePasswordRequest,
    EmailVerificationRequest,
    PasswordResetConfirm,
    PasswordResetRequest,
    RefreshTokenRequest,
    RegistrationResponse,
    ResendVerificationRequest,
    TokenResponse,
    UpdateProfileRequest,
    UserLoginRequest,
    UserProfileResponse,
    UserRegisterRequest,
)
from app.auth.security import (
    create_access_token,
    create_refresh_token,
    decode_jwt_token,
    generate_secure_token,
    hash_password,
    hash_token,
    to_utc,
    token_session_is_stale,
    verify_password,
)
from app.config import settings
from app.database import get_db
from app.rate_limit import client_ip, enforce

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth", tags=["Authentication"])

MAX_FAILED_ATTEMPTS = 5
LOCKOUT_DURATION_MINUTES = 15

# Compared against when the address is unknown so a missing account and a wrong
# password take the same amount of time (no user enumeration by timing).
_DUMMY_PASSWORD_HASH: str | None = None


def _dummy_password_hash() -> str:
    global _DUMMY_PASSWORD_HASH
    if _DUMMY_PASSWORD_HASH is None:
        _DUMMY_PASSWORD_HASH = hash_password("dummy-password-for-timing-parity")
    return _DUMMY_PASSWORD_HASH


def _verify_password_or_dummy(password: str, hashed: str | None) -> bool:
    if not hashed:
        verify_password(password, _dummy_password_hash())
        return False
    return verify_password(password, hashed)


def _reject_unverified(user: User) -> None:
    if settings.email_verification_enforced and not user.is_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "Email address is not verified. Open the verification link we emailed you, "
                "or request a new verification email from the sign-in page."
            ),
        )


def slugify(text: str) -> str:
    cleaned = re.sub(r"[^\w\s-]", "", text.lower()).strip()
    return re.sub(r"[-\s]+", "-", cleaned) or "org"


def set_auth_cookies(response: Response, access_token: str, refresh_token: str):
    """Set secure cookies for authentication."""
    response.set_cookie(
        key="access_token",
        value=access_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        domain=settings.cookie_domain,
        max_age=settings.jwt_access_token_expire_minutes * 60,
    )
    response.set_cookie(
        key="refresh_token",
        value=refresh_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        domain=settings.cookie_domain,
        max_age=settings.jwt_refresh_token_expire_days * 86400,
    )


def clear_auth_cookies(response: Response):
    """Clear authentication cookies."""
    response.delete_cookie(key="access_token", domain=settings.cookie_domain)
    response.delete_cookie(key="refresh_token", domain=settings.cookie_domain)


def issue_email_verification_token(session: Session, user: User) -> str:
    """Invalidate outstanding verification links and return a fresh raw token."""
    outstanding = session.scalars(
        select(EmailVerificationToken).where(
            EmailVerificationToken.user_id == user.id,
            EmailVerificationToken.consumed_at.is_(None),
        )
    ).all()
    for stale in outstanding:
        stale.consumed_at = now()

    raw_token = generate_secure_token(32)
    session.add(
        EmailVerificationToken(
            user_id=user.id,
            token_hash=hash_token(raw_token),
            expires_at=now() + timedelta(hours=VERIFICATION_TOKEN_TTL_HOURS),
        )
    )
    session.flush()
    return raw_token


def dispatch_verification_email(user: User, raw_token: str) -> bool:
    """Send the verification email without letting SMTP failures break the request."""
    if user.is_verified:
        return False
    try:
        return send_verification_email(user.email, user.full_name, raw_token)
    except Exception:  # pragma: no cover - defensive, delivery must never raise
        logger.exception("Unexpected error sending verification email to %s", user.email)
        return False


@router.post("/register", response_model=RegistrationResponse, status_code=status.HTTP_201_CREATED)
def register(
    data: UserRegisterRequest,
    response: Response,
    request: Request,
    session: Session = Depends(get_db),
):
    enforce("register:ip", client_ip(request), limit=30, window_seconds=3600)

    email = data.email.lower().strip()
    existing_user = session.scalar(select(User).where(User.email == email))
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email address already exists.",
        )

    # Create User
    user = User(
        email=email,
        hashed_password=hash_password(data.password),
        full_name=data.full_name.strip(),
        is_active=True,
        is_verified=False,
    )
    session.add(user)
    session.flush()

    org = None
    role = "owner"

    # Check invitation token if provided
    if data.invitation_token:
        h = hash_token(data.invitation_token)
        invite = session.scalar(
            select(OrganizationInvitation).where(
                OrganizationInvitation.token_hash == h,
                OrganizationInvitation.status == "pending",
            )
        )
        # The invitation is bound to the address it was sent to; anyone else
        # holding the link must not inherit a seat in that organization.
        if (
            invite
            and invite.email.lower() == email
            and to_utc(invite.expires_at) > now()
        ):
            org = session.get(Organization, invite.organization_id)
            role = invite.role
            invite.status = "accepted"

    # Otherwise create new organization
    if not org:
        org_name = (
            data.organization_name.strip()
            if data.organization_name
            else f"{data.full_name.strip()}'s Workspace"
        )
        base_slug = slugify(org_name)
        slug = base_slug
        counter = 1
        while session.scalar(select(Organization).where(Organization.slug == slug)):
            slug = f"{base_slug}-{counter}"
            counter += 1

        org = Organization(
            name=org_name,
            slug=slug,
            plan="pro",
            status="active",
            settings={"tier": "pro"},
        )
        session.add(org)
        session.flush()
        role = "owner"

    # Add Organization Membership
    membership = OrganizationMember(
        organization_id=org.id,
        user_id=user.id,
        role=role,
        status="active",
    )
    session.add(membership)

    # Log audit
    audit = AuditLog(
        organization_id=org.id,
        user_id=user.id,
        action="user_registered",
        resource_type="user",
        resource_id=user.id,
        ip_address=request.client.host if request.client else None,
    )
    session.add(audit)
    verification_token = issue_email_verification_token(session, user)
    session.commit()

    email_sent = dispatch_verification_email(user, verification_token)

    # Generate tokens. Cookie sessions are withheld until the address is
    # verified so a fresh registration cannot browse the app half signed-in.
    access_token, _, _ = create_access_token(
        user.id, org.id, role, user.is_superadmin, session_epoch=user.session_epoch
    )
    refresh_token, _, _ = create_refresh_token(user.id, org.id, session_epoch=user.session_epoch)
    if not (settings.email_verification_enforced and not user.is_verified):
        set_auth_cookies(response, access_token, refresh_token)

    return RegistrationResponse(
        access_token=access_token,
        token_type="bearer",
        expires_in=settings.jwt_access_token_expire_minutes * 60,
        user={"id": user.id, "email": user.email, "full_name": user.full_name, "role": role},
        organization={"id": org.id, "name": org.name, "slug": org.slug, "plan": org.plan},
        # Exposed outside production so local and test environments can verify
        # without an inbox; production relies on the emailed link alone.
        verification_token=verification_token if settings.environment != "production" else None,
        verification_email_sent=email_sent,
    )


@router.post("/login", response_model=TokenResponse)
def login(
    data: UserLoginRequest,
    response: Response,
    request: Request,
    session: Session = Depends(get_db),
):
    email = data.email.lower().strip()
    enforce("login:ip", client_ip(request), limit=100, window_seconds=300)
    enforce("login:account", email, limit=20, window_seconds=900)

    user = session.scalar(select(User).where(User.email == email))

    if not user:
        _verify_password_or_dummy(data.password, None)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    # Lockout check
    if user.locked_until and to_utc(user.locked_until) > now():
        wait_seconds = int((to_utc(user.locked_until) - now()).total_seconds())
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Account temporarily locked due to multiple failed attempts. Try again in {wait_seconds // 60 + 1} minutes.",
        )

    # Verify password
    if not _verify_password_or_dummy(data.password, user.hashed_password):
        user.failed_login_attempts += 1
        if user.failed_login_attempts >= MAX_FAILED_ATTEMPTS:
            user.locked_until = now() + timedelta(minutes=LOCKOUT_DURATION_MINUTES)
        session.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    # Reset failure tracking
    user.failed_login_attempts = 0
    user.locked_until = None

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated. Contact support.",
        )

    _reject_unverified(user)

    # Find active organization membership
    member = session.scalar(
        select(OrganizationMember)
        .where(OrganizationMember.user_id == user.id, OrganizationMember.status == "active")
        .order_by(OrganizationMember.joined_at.asc())
    )

    if not member:
        # Fallback or create default org
        from app.auth.dependencies import get_default_organization
        org = get_default_organization(session)
        member = OrganizationMember(organization_id=org.id, user_id=user.id, role="owner")
        session.add(member)
        session.flush()
    else:
        org = session.get(Organization, member.organization_id)

    # Audit log
    audit = AuditLog(
        organization_id=org.id if org else None,
        user_id=user.id,
        action="user_login",
        resource_type="session",
        ip_address=request.client.host if request.client else None,
    )
    session.add(audit)
    session.commit()

    role = "super_admin" if user.is_superadmin else member.role
    access_token, _, _ = create_access_token(
        user.id, org.id, role, user.is_superadmin, session_epoch=user.session_epoch
    )
    refresh_token, _, _ = create_refresh_token(user.id, org.id, session_epoch=user.session_epoch)
    set_auth_cookies(response, access_token, refresh_token)

    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        expires_in=settings.jwt_access_token_expire_minutes * 60,
        user={"id": user.id, "email": user.email, "full_name": user.full_name, "role": role},
        organization={"id": org.id, "name": org.name, "slug": org.slug, "plan": org.plan},
    )


@router.post("/verify-email")
def verify_email(
    data: EmailVerificationRequest,
    request: Request,
    session: Session = Depends(get_db),
):
    enforce("verify-email:ip", client_ip(request), limit=30, window_seconds=900)

    record = session.scalar(
        select(EmailVerificationToken).where(
            EmailVerificationToken.token_hash == hash_token(data.token.strip()),
            EmailVerificationToken.consumed_at.is_(None),
        )
    )
    if not record or to_utc(record.expires_at) <= now():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This verification link is invalid or has expired. Request a new one from the sign-in page.",
        )

    user = session.get(User, record.user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    now_ts = now()
    user.is_verified = True
    user.updated_at = now_ts
    record.consumed_at = now_ts

    # Any other outstanding links for this account become useless once verified.
    for sibling in session.scalars(
        select(EmailVerificationToken).where(
            EmailVerificationToken.user_id == user.id,
            EmailVerificationToken.consumed_at.is_(None),
        )
    ).all():
        sibling.consumed_at = now_ts

    session.add(
        AuditLog(
            user_id=user.id,
            action="email_verified",
            resource_type="user",
            resource_id=user.id,
            ip_address=request.client.host if request.client else None,
        )
    )
    session.commit()

    return {
        "status": "ok",
        "message": "Email address verified. You can now sign in.",
        "email": user.email,
    }


@router.post("/resend-verification")
def resend_verification(
    data: ResendVerificationRequest,
    request: Request,
    session: Session = Depends(get_db),
):
    email = data.email.lower().strip()
    enforce("resend-verification:ip", client_ip(request), limit=10, window_seconds=3600)
    enforce("resend-verification:email", email, limit=3, window_seconds=3600)

    # Serialize resend requests for the same account. This protects against
    # double-clicks and concurrent browser tabs even when multiple API workers
    # receive the requests at the same time.
    user = session.scalar(select(User).where(User.email == email).with_for_update())
    payload: dict = {
        "status": "ok",
        "message": "If this address still needs verification, a new verification email is on its way.",
    }

    if user and not user.is_verified:
        latest = session.scalar(select(EmailVerificationToken).where(
            EmailVerificationToken.user_id == user.id,
        ).order_by(EmailVerificationToken.created_at.desc()).limit(1))
        if settings.mail_send_enabled and latest and latest.created_at and (now() - to_utc(latest.created_at)).total_seconds() < settings.verification_resend_cooldown_seconds:
            payload["verification_email_sent"] = False
            payload["retry_after"] = max(1, int(settings.verification_resend_cooldown_seconds - (now() - to_utc(latest.created_at)).total_seconds()))
            if settings.environment != "production":
                payload["verification_token"] = None
            session.rollback()
            return payload
        raw_token = issue_email_verification_token(session, user)
        session.commit()
        sent = dispatch_verification_email(user, raw_token)
        if settings.environment != "production":
            payload["verification_email_sent"] = sent
            payload["verification_token"] = raw_token

    return payload


@router.post("/refresh", response_model=TokenResponse)
def refresh_token(
    response: Response,
    request: Request,
    data: RefreshTokenRequest | None = None,
    refresh_token_cookie: str | None = Cookie(default=None, alias="refresh_token"),
    session: Session = Depends(get_db),
):
    enforce("refresh:ip", client_ip(request), limit=300, window_seconds=300)

    token = (data.refresh_token if data and data.refresh_token else None) or refresh_token_cookie
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token required.")

    try:
        payload = decode_jwt_token(token)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc))

    if payload.get("type") != "refresh":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token type.")

    jti = payload.get("jti")
    if jti and session.scalar(select(RevokedToken).where(RevokedToken.jti == jti)):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token has been revoked.")

    user_id = payload.get("sub")
    org_id = payload.get("org_id")
    user = session.get(User, user_id)
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User inactive or not found.")

    _reject_unverified(user)

    if token_session_is_stale(payload, user.session_epoch):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired after a password change. Please log in again.",
        )

    org = session.get(Organization, org_id) if org_id else None
    if not org or org.status != "active":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Organization not found or inactive."
        )

    member = session.scalar(
        select(OrganizationMember).where(
            OrganizationMember.organization_id == org_id,
            OrganizationMember.user_id == user_id,
            OrganizationMember.status == "active",
        )
    )
    if not member and not user.is_superadmin:
        raise HTTPException(401, "Workspace membership is no longer active.")
    if not jti or not payload.get("exp"):
        raise HTTPException(401, "Refresh token is missing session metadata.")
    role = "super_admin" if user.is_superadmin else member.role

    # Rotation: the presented refresh token is single-use, so a leaked token
    # cannot be replayed alongside the client that already exchanged it.
    if jti and payload.get("exp"):
        session.add(
            RevokedToken(
                jti=jti,
                expires_at=datetime.fromtimestamp(payload["exp"], tz=timezone.utc),
            )
        )

    new_access, _, _ = create_access_token(
        user.id, org.id, role, user.is_superadmin, session_epoch=user.session_epoch
    )
    new_refresh, _, _ = create_refresh_token(user.id, org.id, session_epoch=user.session_epoch)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        if not session.scalar(select(RevokedToken.id).where(RevokedToken.jti == jti)):
            raise
        raise HTTPException(401, "Refresh token has already been used.") from None
    set_auth_cookies(response, new_access, new_refresh)

    return TokenResponse(
        access_token=new_access,
        token_type="bearer",
        expires_in=settings.jwt_access_token_expire_minutes * 60,
        user={"id": user.id, "email": user.email, "full_name": user.full_name, "role": role},
        organization={"id": org.id, "name": org.name, "slug": org.slug, "plan": org.plan},
    )


@router.post("/logout-all")
def logout_all(response: Response, user: User = Depends(get_current_user), session: Session = Depends(get_db)):
    """Invalidate every existing access and refresh token for this account."""
    session.execute(update(User).where(User.id == user.id).values(session_epoch=User.session_epoch + 1))
    session.add(AuditLog(user_id=user.id, action="logout_all", resource_type="session"))
    session.commit()
    clear_auth_cookies(response)
    return {"status": "ok"}


@router.post("/logout")
def logout(
    response: Response,
    request: Request,
    session: Session = Depends(get_db),
):
    token = request.cookies.get("access_token")
    if not token and request.headers.get("authorization", "").startswith("Bearer "):
        token = request.headers.get("authorization", "").split(" ", 1)[1]

    tokens = [token, request.cookies.get("refresh_token")]
    for candidate in tokens:
        if not candidate:
            continue
        try:
            payload = decode_jwt_token(candidate)
            jti = payload.get("jti")
            exp = payload.get("exp")
            if jti and exp:
                already_revoked = session.scalar(
                    select(RevokedToken).where(RevokedToken.jti == jti)
                )
                if not already_revoked:
                    expires_at = datetime.fromtimestamp(exp, tz=timezone.utc)
                    session.add(RevokedToken(jti=jti, expires_at=expires_at))
        except Exception:
            continue
    session.commit()

    clear_auth_cookies(response)
    return {"status": "ok", "message": "Successfully logged out."}


@router.get("/me", response_model=UserProfileResponse)
def get_me(
    ctx: TenantContext = Depends(get_tenant_context),
    session: Session = Depends(get_db),
):
    user = ctx.user
    if not user:
        # The tenant context falls back to the default organization for legacy
        # data APIs, but the session endpoint must never present an anonymous
        # request as a signed-in user.
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please log in.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Load all user org memberships
    memberships = session.scalars(
        select(OrganizationMember)
        .where(OrganizationMember.user_id == user.id, OrganizationMember.status == "active")
    ).all()

    org_list = []
    for m in memberships:
        o = session.get(Organization, m.organization_id)
        if o:
            org_list.append({
                "id": o.id,
                "name": o.name,
                "slug": o.slug,
                "plan": o.plan,
                "role": m.role,
            })

    active_org_dict = {
        "id": ctx.organization.id,
        "name": ctx.organization.name,
        "slug": ctx.organization.slug,
        "plan": ctx.organization.plan,
        "role": ctx.role,
    }

    return UserProfileResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        avatar_url=user.avatar_url,
        is_active=user.is_active,
        is_verified=user.is_verified,
        is_superadmin=user.is_superadmin,
        created_at=user.created_at,
        active_organization=active_org_dict,
        organizations=org_list,
    )


@router.put("/profile")
def update_profile(
    data: UpdateProfileRequest,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    if data.full_name is not None:
        user.full_name = data.full_name.strip()
    if data.avatar_url is not None:
        user.avatar_url = data.avatar_url.strip() or None
    user.updated_at = now()
    session.commit()
    return {"status": "ok", "message": "Profile updated successfully."}


@router.post("/change-password")
def change_password(
    data: ChangePasswordRequest,
    response: Response,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    if not verify_password(data.current_password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect.",
        )
    user.hashed_password = hash_password(data.new_password)
    user.session_epoch = int(user.session_epoch or 0) + 1
    user.updated_at = now()
    session.commit()

    # Every token minted before this change is now rejected. Re-issue the
    # caller's own credentials so the browser that made the change stays signed
    # in while other devices are logged out.
    member = session.scalar(
        select(OrganizationMember)
        .where(OrganizationMember.user_id == user.id, OrganizationMember.status == "active")
        .order_by(OrganizationMember.joined_at.asc())
    )
    if member:
        org = session.get(Organization, member.organization_id)
        if org:
            role = "super_admin" if user.is_superadmin else member.role
            access_token, _, _ = create_access_token(
        user.id, org.id, role, user.is_superadmin, session_epoch=user.session_epoch
    )
            refresh_token, _, _ = create_refresh_token(user.id, org.id, session_epoch=user.session_epoch)
            set_auth_cookies(response, access_token, refresh_token)

    return {"status": "ok", "message": "Password changed successfully."}


@router.post("/switch-org/{org_id}", response_model=TokenResponse)
def switch_organization(
    org_id: str,
    response: Response,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    member = session.scalar(
        select(OrganizationMember).where(
            OrganizationMember.organization_id == org_id,
            OrganizationMember.user_id == user.id,
            OrganizationMember.status == "active",
        )
    )
    if not member and not user.is_superadmin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not an active member of this organization.",
        )

    org = session.get(Organization, org_id)
    if not org or org.status != "active":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Organization not found or inactive.",
        )

    role = "super_admin" if user.is_superadmin else (member.role if member else "rep")
    new_access, _, _ = create_access_token(
        user.id, org.id, role, user.is_superadmin, session_epoch=user.session_epoch
    )
    new_refresh, _, _ = create_refresh_token(user.id, org.id, session_epoch=user.session_epoch)
    set_auth_cookies(response, new_access, new_refresh)

    return TokenResponse(
        access_token=new_access,
        token_type="bearer",
        expires_in=settings.jwt_access_token_expire_minutes * 60,
        user={"id": user.id, "email": user.email, "full_name": user.full_name, "role": role},
        organization={"id": org.id, "name": org.name, "slug": org.slug, "plan": org.plan},
    )


@router.post("/forgot-password")
def forgot_password(
    data: PasswordResetRequest,
    request: Request,
    session: Session = Depends(get_db),
):
    email = data.email.lower().strip()
    enforce("forgot-password:ip", client_ip(request), limit=10, window_seconds=900)
    enforce("forgot-password:email", email, limit=3, window_seconds=900)

    user = session.scalar(select(User).where(User.email == email))
    payload: dict = {
        "status": "ok",
        "message": "If this email is registered, a password reset link has been dispatched.",
    }
    if user:
        # Only the newest link works, and the raw token is never handed back to
        # the caller: it belongs in the recipient's inbox alone.
        for stale in session.scalars(
            select(PasswordResetToken).where(
                PasswordResetToken.user_id == user.id,
                PasswordResetToken.consumed_at.is_(None),
            )
        ).all():
            stale.consumed_at = now()

        raw_token = generate_secure_token(32)
        reset = PasswordResetToken(
            user_id=user.id,
            token_hash=hash_token(raw_token),
            expires_at=now() + timedelta(hours=2),
        )
        session.add(reset)
        session.commit()
        logger.info("Password reset token issued for %s", email)
        if settings.environment != "production":
            # Local/testing convenience only; never exposed by a production build.
            payload["reset_token"] = raw_token
    return payload


@router.post("/reset-password")
def reset_password(
    data: PasswordResetConfirm,
    session: Session = Depends(get_db),
):
    h = hash_token(data.token)
    reset = session.scalar(
        select(PasswordResetToken).where(
            PasswordResetToken.token_hash == h,
            PasswordResetToken.consumed_at.is_(None),
        )
    )
    if not reset or to_utc(reset.expires_at) <= now():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password reset token is invalid or has expired.",
        )

    user = session.get(User, reset.user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    user.hashed_password = hash_password(data.new_password)
    user.failed_login_attempts = 0
    user.locked_until = None
    user.updated_at = now()
    # Retire every session and every other outstanding reset link: a reset is
    # the recovery path after a compromise, so nothing older may stay valid.
    user.session_epoch = int(user.session_epoch or 0) + 1
    reset.consumed_at = now()
    for sibling in session.scalars(
        select(PasswordResetToken).where(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.consumed_at.is_(None),
        )
    ).all():
        sibling.consumed_at = now()
    session.commit()

    return {"status": "ok", "message": "Password reset successfully. You may now log in."}
