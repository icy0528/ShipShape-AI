"""User lifecycle, password verification and revocable JWT sessions."""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.security import (
    MIN_PASSWORD_LENGTH,
    create_access_token,
    hash_password,
    verify_password,
)
from app.core.config import Settings
from app.core.errors import AuthenticationError, ConflictError
from app.models.project import Project
from app.models.user import AuthSession, User

EMAIL_RE = re.compile(r"^[^@\s]{1,200}@[^@\s]{1,100}$")


def normalize_email(email: str) -> str:
    normalized = email.strip().lower()
    if len(normalized) > 320 or not EMAIL_RE.fullmatch(normalized):
        raise ValueError("email is invalid")
    return normalized


@dataclass(frozen=True)
class IssuedToken:
    token: str
    expires_at: datetime
    session: AuthSession
    user: User


async def get_user_by_email(session: AsyncSession, email: str) -> User | None:
    return await session.scalar(
        select(User).where(func.lower(User.email) == email.strip().lower())
    )


async def create_user(
    session: AsyncSession, *, email: str, password: str
) -> User:
    normalized = normalize_email(email)
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(
            f"password must be at least {MIN_PASSWORD_LENGTH} characters"
        )
    existing = await get_user_by_email(session, normalized)
    if existing is not None:
        raise ConflictError("该邮箱已注册。", code="email_exists")
    user = User(
        email=normalized,
        password_hash=hash_password(password),
        is_active=True,
    )
    session.add(user)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise ConflictError("该邮箱已注册。", code="email_exists") from exc
    await session.refresh(user)
    return user


async def authenticate(
    session: AsyncSession, *, email: str, password: str
) -> User:
    try:
        normalized = normalize_email(email)
    except ValueError as exc:
        # Keep the failure path indistinguishable and do not query by malformed input.
        raise AuthenticationError("邮箱或密码错误。", code="invalid_credentials") from exc
    user = await session.scalar(
        select(User).where(func.lower(User.email) == normalized)
    )
    # Always perform a hash verification to reduce timing differences.
    dummy_hash = (
        "scrypt$16384$8$1$AAAAAAAAAAAAAAAAAAAAAA$"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    )
    encoded = user.password_hash if user is not None else dummy_hash
    password_ok = verify_password(password, encoded)
    if user is None or not password_ok or not user.is_active:
        raise AuthenticationError("邮箱或密码错误。", code="invalid_credentials")
    return user


async def issue_session(
    session: AsyncSession, *, user: User, settings: Settings
) -> IssuedToken:
    token, jti, expires_at = create_access_token(
        user_id=user.id, settings=settings
    )
    auth_session = AuthSession(
        user_id=user.id,
        jti=jti,
        expires_at=expires_at,
    )
    session.add(auth_session)
    await session.commit()
    await session.refresh(auth_session)
    return IssuedToken(
        token=token,
        expires_at=expires_at,
        session=auth_session,
        user=user,
    )


async def revoke_session(
    session: AsyncSession, auth_session: AuthSession
) -> None:
    if auth_session.revoked_at is None:
        auth_session.revoked_at = datetime.now(UTC)
        await session.commit()


async def claim_unowned_projects(
    session: AsyncSession, *, user: User
) -> int:
    """Explicit operator migration path for legacy rows with owner_id NULL."""

    result = await session.execute(
        update(Project)
        .where(Project.owner_id.is_(None))
        .values(owner_id=user.id)
    )
    await session.commit()
    return int(result.rowcount or 0)


async def load_active_session(
    session: AsyncSession, *, jti: str
) -> tuple[AuthSession, User] | None:
    row = await session.scalar(
        select(AuthSession).where(AuthSession.jti == jti)
    )
    if row is None or row.revoked_at is not None:
        return None
    if row.expires_at <= datetime.now(UTC):
        return None
    user = await session.get(User, row.user_id)
    if user is None or not user.is_active:
        return None
    return row, user


def user_id_from_claim(payload: dict) -> uuid.UUID:
    try:
        return uuid.UUID(str(payload.get("sub")))
    except (ValueError, TypeError) as exc:
        raise AuthenticationError("登录凭证无效。", code="invalid_token") from exc
