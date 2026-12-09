"""Test-only helpers for creating authenticated clients."""

from __future__ import annotations

import httpx
from sqlalchemy import select

from app.auth.security import hash_password
from app.auth.service import issue_session
from app.models.user import User

DEFAULT_TEST_EMAIL = "test-owner@example.test"
DEFAULT_TEST_PASSWORD = "correct-horse-battery-staple"


async def create_user_token(
    app,
    *,
    email: str = DEFAULT_TEST_EMAIL,
    password: str = DEFAULT_TEST_PASSWORD,
) -> tuple[User, str]:
    async with app.state.db.session_factory() as session:
        user = await session.scalar(select(User).where(User.email == email))
        if user is None:
            user = User(
                email=email,
                password_hash=hash_password(password),
                is_active=True,
            )
            session.add(user)
            await session.commit()
            await session.refresh(user)
        token = await issue_session(
            session, user=user, settings=app.state.settings
        )
        return user, token.token


def auth_client(app, token: str) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
        headers={"Authorization": f"Bearer {token}"},
    )
