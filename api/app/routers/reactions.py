"""좋아요/싫어요.

인증: 카카오/구글 앱키가 아직 없으므로 **개발용 스텁 인증**으로 동작시킨다.
`X-Dev-User` 헤더 값을 provider='dev' 사용자로 취급한다. 실제 소셜 로그인은
앱키 발급 후 `provider='kakao'|'google'` 로 붙이면 되고, 아래 로직은 그대로 쓴다.

정치적 중립성 주의(`docs/01_기획.md` 7절): 반응 수치로 정렬·순위를 노출하면
특정 정당·법안에 유리해 보일 수 있다. 이 API는 집계만 돌려주고 정렬은 하지 않는다.
"""

from __future__ import annotations

import time
from collections import defaultdict

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db import SessionDep
from app.models import Reaction, ReactionCount, User
from app.models.enums import ItemType
from app.schemas.items import ReactionCounts, ReactionIn, ReactionOut


def _require_enabled() -> None:
    """운영에서는 로그인이 붙기 전까지 끈다 (REACTIONS_ENABLED, config.reactions_on)."""
    if not get_settings().reactions_on:
        raise HTTPException(403, "좋아요/싫어요는 로그인 기능과 함께 열립니다.")


router = APIRouter(
    prefix="/api/reactions", tags=["reactions"], dependencies=[Depends(_require_enabled)]
)

# 최소 레이트리밋. 프로세스 메모리 기반이므로 다중 워커에서는 정확하지 않다.
# 운영에서는 Redis 로 옮길 것 (Celery 브로커로 Redis 를 들이면 함께 쓰면 된다).
_RATE_LIMIT = 30  # 분당
_hits: dict[str, list[float]] = defaultdict(list)


def _check_rate_limit(key: str) -> None:
    now = time.monotonic()
    window = _hits[key]
    window[:] = [t for t in window if now - t < 60]
    if len(_hits) > 10_000:
        # 키(사용자)가 끝없이 늘어 메모리가 새지 않게 — 창이 빈 키를 정리한다
        for stale in [k for k, v in _hits.items() if not v or now - v[-1] >= 60]:
            _hits.pop(stale, None)
        window = _hits[key]
    if len(window) >= _RATE_LIMIT:
        raise HTTPException(429, "요청이 너무 잦습니다. 잠시 후 다시 시도해 주세요.")
    window.append(now)


async def _dev_user(session: AsyncSession, dev_user: str) -> User:
    stmt = (
        pg_insert(User)
        .values(provider="dev", provider_uid=dev_user, nickname=dev_user)
        .on_conflict_do_nothing(constraint="uq_provider_uid")
    )
    await session.execute(stmt)
    result = await session.execute(
        select(User).where(User.provider == "dev", User.provider_uid == dev_user)
    )
    return result.scalar_one()


async def _recount(session: AsyncSession, target_type: ItemType, target_id: str) -> ReactionCounts:
    """집계를 다시 센다.

    증감 연산 대신 전체 재계산을 쓴다. 이 규모에서는 비용이 무의미하고,
    중복 집계로 카운트가 어긋나는 사고를 원천 차단한다.
    """
    rows = await session.execute(
        select(Reaction.reaction, func.count())
        .where(Reaction.target_type == target_type, Reaction.target_id == target_id)
        .group_by(Reaction.reaction)
    )
    likes = dislikes = 0
    for value, count in rows:
        if value == 1:
            likes = count
        elif value == -1:
            dislikes = count

    await session.execute(
        pg_insert(ReactionCount)
        .values(target_type=target_type, target_id=target_id, likes=likes, dislikes=dislikes)
        .on_conflict_do_update(
            index_elements=[ReactionCount.target_type, ReactionCount.target_id],
            set_={"likes": likes, "dislikes": dislikes, "updated_at": func.now()},
        )
    )
    return ReactionCounts(likes=likes, dislikes=dislikes)


@router.post("", response_model=ReactionOut)
async def react(
    session: SessionDep,
    payload: ReactionIn,
    x_dev_user: str | None = Header(None, alias="X-Dev-User"),
) -> ReactionOut:
    """1인 1표. `reaction=0` 은 취소다."""
    if payload.reaction not in (1, -1, 0):
        raise HTTPException(400, "reaction 은 1(좋아요) / -1(싫어요) / 0(취소) 중 하나입니다.")
    if not x_dev_user:
        # 실제 서비스에서는 여기서 JWT 를 검증한다.
        raise HTTPException(401, "로그인이 필요합니다. (개발 중에는 X-Dev-User 헤더를 쓰세요)")

    _check_rate_limit(x_dev_user)
    user = await _dev_user(session, x_dev_user)

    existing = await session.execute(
        select(Reaction).where(
            Reaction.target_type == payload.target_type,
            Reaction.target_id == payload.target_id,
            Reaction.user_id == user.id,
        )
    )
    row = existing.scalar_one_or_none()

    if payload.reaction == 0:
        if row is not None:
            await session.delete(row)
        my_reaction = None
    elif row is None:
        session.add(
            Reaction(
                target_type=payload.target_type,
                target_id=payload.target_id,
                user_id=user.id,
                reaction=payload.reaction,
            )
        )
        my_reaction = payload.reaction
    else:
        row.reaction = payload.reaction
        my_reaction = payload.reaction

    await session.flush()
    counts = await _recount(session, payload.target_type, payload.target_id)
    await session.commit()

    return ReactionOut(
        target_type=payload.target_type,
        target_id=payload.target_id,
        my_reaction=my_reaction,
        counts=counts,
    )


@router.get("/me", response_model=list[ReactionOut])
async def my_reactions(
    session: SessionDep,
    x_dev_user: str | None = Header(None, alias="X-Dev-User"),
) -> list[ReactionOut]:
    if not x_dev_user:
        raise HTTPException(401, "로그인이 필요합니다.")
    result = await session.execute(
        select(User).where(User.provider == "dev", User.provider_uid == x_dev_user)
    )
    user = result.scalar_one_or_none()
    if user is None:
        return []
    rows = await session.execute(
        select(Reaction, ReactionCount).outerjoin(
            ReactionCount,
            (ReactionCount.target_type == Reaction.target_type)
            & (ReactionCount.target_id == Reaction.target_id),
        ).where(Reaction.user_id == user.id)
    )
    return [
        ReactionOut(
            target_type=reaction.target_type,
            target_id=reaction.target_id,
            my_reaction=reaction.reaction,
            counts=ReactionCounts(likes=counts.likes, dislikes=counts.dislikes)
            if counts
            else ReactionCounts(),
        )
        for reaction, counts in rows
    ]
