"""Auth router — register, login, refresh, logout."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Header, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.core.database import get_db
from app.core.exceptions import (
    AuthenticationError,
    ConflictError,
    InvalidTokenError,
)
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.repositories import UserRepo, OrgRepo
from app.schemas import (
    LoginRequest,
    OrgCreate,
    RegisterRequest,
    RefreshRequest,
    TokenResponse,
    UserResponse,
)

router = APIRouter()


@router.post("/register", response_model=TokenResponse, status_code=201)
async def register(
    body: RegisterRequest,
    org: OrgCreate,
    db: AsyncSession = Depends(get_db),
):
    """Register a new user and create their personal organization."""
    user_repo = UserRepo(db)
    org_repo = OrgRepo(db)

    if await user_repo.get_by_email(body.email):
        raise ConflictError("Email already registered")
    if await user_repo.get_by_username(body.username):
        raise ConflictError("Username already taken")
    if await org_repo.get_by_slug(org.slug):
        raise ConflictError("Organization slug already taken")

    user = await user_repo.create(
        email=body.email,
        username=body.username,
        full_name=body.full_name,
        hashed_password=hash_password(body.password),
    )
    organization = await org_repo.create(
        name=org.name,
        slug=org.slug,
        description=org.description,
    )
    await org_repo.add_member(organization.id, user.id, role="owner")

    access_token = create_access_token(user.id, organization.id, "owner")
    refresh_token = create_refresh_token(user.id)

    settings = get_settings()
    expires_at = datetime.now(UTC) + timedelta(days=settings.refresh_token_expire_days)
    token_hash = hashlib.sha256(refresh_token.encode()).hexdigest()
    await user_repo.save_refresh_token(
        user_id=user.id,
        token_hash=token_hash,
        expires_at=expires_at,
    )

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=settings.access_token_expire_minutes * 60,
    )


@router.post("/login", response_model=TokenResponse)
async def login(
    body: LoginRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """Login with email + password."""
    user_repo = UserRepo(db)
    user = await user_repo.get_by_email(body.email)
    if not user or not verify_password(body.password, user.hashed_password):
        raise AuthenticationError("Invalid email or password")
    if not user.is_active:
        raise AuthenticationError("Account is disabled")

    # Get primary org
    org_repo = OrgRepo(db)
    orgs = await org_repo.get_user_orgs(user.id)
    org_id = orgs[0].id if orgs else ""
    role = "owner"
    if orgs:
        member = await org_repo.get_member(orgs[0].id, user.id)
        role = member.role if member else "developer"

    settings = get_settings()
    access_token = create_access_token(user.id, org_id, role)
    refresh_token = create_refresh_token(user.id)

    expires_at = datetime.now(UTC) + timedelta(days=settings.refresh_token_expire_days)
    token_hash = hashlib.sha256(refresh_token.encode()).hexdigest()
    ip = request.client.host if request.client else None
    ua = request.headers.get("user-agent")
    await user_repo.save_refresh_token(
        user_id=user.id,
        token_hash=token_hash,
        expires_at=expires_at,
        user_agent=ua,
        ip_address=ip,
    )
    await user_repo.update(user.id, last_login_at=datetime.now(UTC))

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=settings.access_token_expire_minutes * 60,
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh(body: RefreshRequest, db: AsyncSession = Depends(get_db)):
    """Get a new access token using a refresh token."""
    user_repo = UserRepo(db)
    payload = decode_token(body.refresh_token, expected_type="refresh")
    user_id = payload.get("sub")

    token_hash = hashlib.sha256(body.refresh_token.encode()).hexdigest()
    rt = await user_repo.get_refresh_token(token_hash)
    if not rt or rt.expires_at < datetime.now(UTC).replace(tzinfo=None):
        raise InvalidTokenError("Refresh token is invalid or expired")

    # Rotate refresh token
    await user_repo.revoke_refresh_token(token_hash)
    new_refresh = create_refresh_token(user_id)

    settings = get_settings()
    new_expires_at = datetime.now(UTC) + timedelta(days=settings.refresh_token_expire_days)
    new_hash = hashlib.sha256(new_refresh.encode()).hexdigest()
    await user_repo.save_refresh_token(user_id, new_hash, new_expires_at)

    # Get user org
    org_repo = OrgRepo(db)
    orgs = await org_repo.get_user_orgs(user_id)
    org_id = orgs[0].id if orgs else ""

    new_access = create_access_token(user_id, org_id, "developer")
    return TokenResponse(
        access_token=new_access,
        refresh_token=new_refresh,
        expires_in=settings.access_token_expire_minutes * 60,
    )


@router.post("/logout", status_code=204)
async def logout(
    body: RefreshRequest,
    db: AsyncSession = Depends(get_db),
):
    """Revoke a refresh token."""
    user_repo = UserRepo(db)
    token_hash = hashlib.sha256(body.refresh_token.encode()).hexdigest()
    await user_repo.revoke_refresh_token(token_hash)
    return None


@router.get("/me", response_model=UserResponse)
async def get_me(
    authorization: str = Header(...),
    db: AsyncSession = Depends(get_db),
):
    """Get current authenticated user."""
    token = authorization.removeprefix("Bearer ").strip()
    payload = decode_token(token)
    user_repo = UserRepo(db)
    user = await user_repo.get_by_id(payload["sub"])
    if not user:
        raise AuthenticationError("User not found")
    return user
