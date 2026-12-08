from datetime import datetime
from typing import Any
from pydantic import BaseModel, EmailStr, Field


class UserRegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=1, max_length=200)
    organization_name: str | None = Field(default=None, max_length=200)
    invitation_token: str | None = None


class UserLoginRequest(BaseModel):
    # Deliberately a plain string: sign-in must authenticate accounts that
    # already exist (seeded/demo addresses, historical rows) instead of
    # rejecting them with a 422 for an address format registration would not
    # accept. Registration keeps EmailStr validation.
    email: str = Field(min_length=3, max_length=320)
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: dict[str, Any]
    organization: dict[str, Any]


class RegistrationResponse(TokenResponse):
    # Only populated outside production, so local/testing environments can
    # complete verification without an inbox.
    verification_token: str | None = None
    verification_email_sent: bool = False


class EmailVerificationRequest(BaseModel):
    token: str = Field(min_length=8, max_length=256)


class ResendVerificationRequest(BaseModel):
    email: EmailStr


class RefreshTokenRequest(BaseModel):
    refresh_token: str | None = None


class UserProfileResponse(BaseModel):
    id: str
    email: str
    full_name: str
    avatar_url: str | None = None
    is_active: bool
    is_verified: bool
    is_superadmin: bool
    created_at: datetime
    active_organization: dict[str, Any] | None = None
    organizations: list[dict[str, Any]] = []


class UpdateProfileRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=200)
    avatar_url: str | None = Field(default=None, max_length=1000)


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=128)


class PasswordResetRequest(BaseModel):
    email: EmailStr


class PasswordResetConfirm(BaseModel):
    token: str
    new_password: str = Field(min_length=8, max_length=128)


class OrganizationCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    slug: str | None = Field(default=None, max_length=100)
    domain: str | None = Field(default=None, max_length=253)


class OrganizationUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    domain: str | None = Field(default=None, max_length=253)
    settings: dict[str, Any] | None = None


class OrganizationResponse(BaseModel):
    id: str
    name: str
    slug: str
    domain: str | None = None
    plan: str
    status: str
    settings: dict[str, Any] = {}
    created_at: datetime
    member_count: int | None = None
    user_role: str | None = None


class MemberInviteRequest(BaseModel):
    email: EmailStr
    role: str = Field(default="rep", pattern="^(owner|admin|manager|rep|sdr|read_only|custom)$")


class MemberUpdateRequest(BaseModel):
    role: str = Field(default="rep", pattern="^(owner|admin|manager|rep|sdr|read_only|custom)$")
    status: str | None = Field(default=None, pattern="^(active|suspended)$")
    data_scope: str | None = Field(default=None, pattern="^(org_wide|team|own_only)$")
    permissions: dict[str, bool] | None = None


class MemberResponse(BaseModel):
    id: str
    user_id: str
    email: str
    full_name: str
    role: str
    status: str
    data_scope: str = "org_wide"
    permissions: dict[str, bool] = {}
    joined_at: datetime


class PrivilegeAllocationRequest(BaseModel):
    role: str = Field(default="custom", pattern="^(owner|admin|manager|rep|sdr|read_only|custom)$")
    data_scope: str = Field(default="org_wide", pattern="^(org_wide|team|own_only)$")
    permissions: dict[str, bool] = Field(default_factory=dict)


class PrivilegeAllocationResponse(BaseModel):
    member_id: str
    user_id: str
    email: str
    full_name: str
    role: str
    role_title: str
    data_scope: str
    permissions: dict[str, bool]
    effective_permissions: dict[str, bool]
    granted_count: int
    total_count: int
    updated_at: datetime


class InvitationResponse(BaseModel):
    id: str
    email: str
    role: str
    status: str
    expires_at: datetime
    created_at: datetime
    invite_url: str | None = None


class AcceptInvitationRequest(BaseModel):
    token: str
    full_name: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=8, max_length=128)


class OAuthConnectionResponse(BaseModel):
    id: str
    provider: str
    account_email: str
    account_id: str | None = None
    scopes: list[str] = []
    status: str
    error_message: str | None = None
    updated_at: datetime
