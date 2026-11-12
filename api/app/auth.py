"""JWT 발급·검증과 현재 사용자 의존성.

토큰은 Authorization: Bearer 헤더로 받는다. 웹과 API 가 다른 도메인이라
(Vercel / Cloud Run) 교차 쿠키 대신 헤더 토큰을 쓴다 — CORS 설정도
credentials 없이 유지된다.

개발 스텁(X-Dev-User)은 dev 환경에서만 통한다. 운영에서는 JWT 만 받는다.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated

import jwt
from fastapi import Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.db import SessionDep
from app.models import User

ALGORITHM = "HS256"
TOKEN_DAYS = 30  # 재발급 흐름이 없으므로 넉넉히. 민감 권한은 반응(좋아요) 뿐이다.


def issue_token(user: User, settings: Settings | None = None) -> str:
    settings = settings or get_settings()
    now = datetime.now(UTC)
    return jwt.encode(
        {
            "sub": str(user.id),
            "provider": user.provider,
            "nickname": user.nickname,
            "iat": now,
            "exp": now + timedelta(days=TOKEN_DAYS),
        },
        settings.jwt_secret,
        algorithm=ALGORITHM,
    )


def decode_token(token: str, settings: Settings | None = None) -> dict | None:
    settings = settings or get_settings()
    try:
        return jwt.decode(token, settings.jwt_secret, algorithms=[ALGORITHM])
    except jwt.InvalidTokenError:
        return None


async def upsert_user(
    session: AsyncSession, provider: str, provider_uid: str, nickname: str | None
) -> User:
    """소셜 로그인 사용자 upsert — 같은 (provider, uid) 면 기존 계정."""
    await session.execute(
        pg_insert(User)
        .values(provider=provider, provider_uid=provider_uid, nickname=nickname)
        .on_conflict_do_nothing(constraint="uq_provider_uid")
    )
    user = (
        await session.execute(
            select(User).where(User.provider == provider, User.provider_uid == provider_uid)
        )
    ).scalar_one()
    user.nickname = nickname or user.nickname
    user.last_login_at = datetime.now(UTC)
    await session.flush()
    return user


async def current_user(
    session: SessionDep,
    authorization: str | None = Header(None),
    x_dev_user: str | None = Header(None, alias="X-Dev-User"),
) -> User:
    """Bearer JWT 의 사용자. dev 환경에서는 X-Dev-User 스텁도 받는다."""
    if authorization and authorization.startswith("Bearer "):
        claims = decode_token(authorization.removeprefix("Bearer "))
        if claims is None:
            raise HTTPException(401, "로그인이 만료됐어요. 다시 로그인해 주세요.")
        try:
            user_id = uuid.UUID(str(claims.get("sub")))
        except ValueError:
            raise HTTPException(401, "로그인이 만료됐어요. 다시 로그인해 주세요.") from None
        user = await session.get(User, user_id)
        if user is None:
            raise HTTPException(401, "탈퇴한 계정입니다. 다시 로그인해 주세요.")
        return user
    if x_dev_user and not get_settings().is_prod:
        return await upsert_user(session, "dev", x_dev_user, x_dev_user)
    raise HTTPException(401, "로그인이 필요합니다.")


CurrentUser = Annotated[User, Depends(current_user)]


def is_admin(user: User, settings: Settings | None = None) -> bool:
    """ADMIN_USER_IDS 에 적힌 계정만 관리자다 (config 참고)."""
    settings = settings or get_settings()
    return str(user.id).lower() in settings.admin_user_id_set


async def admin_user(user: CurrentUser) -> User:
    """관리자 페이지 의존성 — 로그인은 됐지만 관리자가 아니면 403."""
    if not is_admin(user):
        raise HTTPException(403, "관리자만 쓸 수 있어요.")
    return user


AdminUser = Annotated[User, Depends(admin_user)]
