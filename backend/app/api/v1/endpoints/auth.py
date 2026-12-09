"""Login, current-user and logout endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    current_auth_session,
    get_app_settings,
    get_current_user,
    get_session,
)
from app.auth.audit import record_security_event
from app.auth.service import authenticate, issue_session, revoke_session
from app.core.config import Settings
from app.core.errors import AuthenticationError
from app.core.responses import success_envelope
from app.models.user import User
from app.schemas.auth import AuthToken, AuthUser, LoginRequest
from app.schemas.common import ApiResponse

router = APIRouter(prefix="/auth", tags=["auth"])


def _user_data(user: User) -> AuthUser:
    return AuthUser(id=user.id, email=user.email)


@router.post(
    "/login",
    response_model=ApiResponse[AuthToken],
    summary="Authenticate with email and password",
)
async def login(
    request: Request,
    payload: LoginRequest,
    response: Response,
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_app_settings),
) -> dict:
    try:
        user = await authenticate(
            session, email=payload.email, password=payload.password
        )
    except AuthenticationError as exc:
        await record_security_event(
            session,
            action="auth.login",
            target_type="auth",
            target_id="login",
            result="failure",
            details={"email": payload.email.strip().lower()[:320]},
        )
        raise exc

    issued = await issue_session(session, user=user, settings=settings)
    response.set_cookie(
        key=settings.auth_cookie_name,
        value=issued.token,
        max_age=settings.auth_access_token_minutes * 60,
        httponly=True,
        secure=settings.is_production,
        samesite="lax",
        path="/",
    )
    await record_security_event(
        session,
        action="auth.login",
        target_type="user",
        target_id=str(user.id),
        result="success",
        actor_id=user.id,
    )
    data = AuthToken(
        access_token=issued.token,
        expires_at=issued.expires_at,
        user=_user_data(user),
    )
    return success_envelope(data.model_dump(mode="json"), request=request)


@router.get(
    "/me",
    response_model=ApiResponse[AuthUser],
    summary="Return the authenticated user",
)
async def me(
    request: Request,
    user: User = Depends(get_current_user),
) -> dict:
    return success_envelope(_user_data(user).model_dump(mode="json"), request=request)


@router.post(
    "/logout",
    response_model=ApiResponse[dict],
    summary="Revoke the current session and clear the cookie",
)
async def logout(
    request: Request,
    response: Response,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_app_settings),
) -> dict:
    auth_session = current_auth_session(request)
    if auth_session is not None:
        await revoke_session(session, auth_session)
    response.delete_cookie(settings.auth_cookie_name, path="/")
    await record_security_event(
        session,
        action="auth.logout",
        target_type="user",
        target_id=str(user.id),
        result="success",
        actor_id=user.id,
    )
    return success_envelope({"logged_out": True}, request=request)
