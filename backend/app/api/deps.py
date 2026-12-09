"""Shared FastAPI dependencies."""

from __future__ import annotations

from collections.abc import AsyncIterator

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.audit import record_security_event
from app.auth.security import decode_access_token
from app.auth.service import load_active_session
from app.core.config import Settings
from app.core.errors import AuthenticationError
from app.db.session import Database
from app.models.user import AuthSession, User
from app.services.project_storage import ProjectStorage


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_database(request: Request) -> Database:
    return request.app.state.db


def get_project_storage(request: Request) -> ProjectStorage:
    return request.app.state.storage


async def get_session(
    database: Database = Depends(get_database),
) -> AsyncIterator[AsyncSession]:
    """Request-scoped session; rolls back on error and always closes."""

    async with database.session_factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


def _extract_bearer(request: Request) -> str | None:
    header = request.headers.get("Authorization", "").strip()
    if header.lower().startswith("bearer "):
        value = header[7:].strip()
        return value or None
    return None


async def get_current_user(
    request: Request,
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_app_settings),
) -> User:
    """Resolve a real server-side user from a cookie or Bearer JWT."""

    token = request.cookies.get(settings.auth_cookie_name) or _extract_bearer(
        request
    )
    if not token:
        raise AuthenticationError("请先登录。", code="unauthenticated")
    try:
        payload = decode_access_token(token, settings)
        result = await load_active_session(
            session, jti=str(payload.get("jti"))
        )
        if result is None:
            raise AuthenticationError(
                "登录已失效，请重新登录。", code="session_revoked"
            )
        auth_session, user = result
        if str(user.id) != str(payload.get("sub")):
            raise AuthenticationError("登录凭证无效。", code="invalid_token")
    except AuthenticationError as exc:
        await record_security_event(
            session,
            action="auth.denied",
            target_type="auth",
            target_id="session",
            result="denied",
            details={"reason": exc.code},
        )
        raise

    request.state.auth_user = user
    request.state.auth_session = auth_session
    return user


def current_auth_session(request: Request) -> AuthSession | None:
    session = getattr(request.state, "auth_session", None)
    return session if isinstance(session, AuthSession) else None
