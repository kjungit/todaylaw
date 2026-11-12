"""관리자 계정 찾기 — ADMIN_USER_IDS 에 넣을 users.id 를 닉네임과 함께 찍는다.

    cd api && uv run python -m app.tools.admin_users                 # 로컬 DB
    cd api && DATABASE_URL="$(cat ~/todaylaw-prod/db-session-url.txt)" \
        uv run python -m app.tools.admin_users                       # 운영 DB

최근 로그인 순. 본인 줄의 id 를 복사해 env ADMIN_USER_IDS 에 넣고 API 를 재배포하면 된다.
"""

from __future__ import annotations

import asyncio

from sqlalchemy import select

from app.db import SessionLocal
from app.models import User


async def main() -> None:
    async with SessionLocal() as session:
        rows = (
            await session.execute(
                select(User).order_by(User.last_login_at.desc().nulls_last()).limit(50)
            )
        ).scalars()
        print(f"{'id':38} {'로그인':8} {'닉네임':16} 마지막 로그인")
        for user in rows:
            stamp = user.last_login_at.strftime("%Y-%m-%d %H:%M") if user.last_login_at else "-"
            print(f"{user.id!s:38} {user.provider:8} {(user.nickname or '-')[:16]:16} {stamp}")


if __name__ == "__main__":
    asyncio.run(main())
