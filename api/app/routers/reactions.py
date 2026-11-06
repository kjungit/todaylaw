"""좋아요/싫어요.

인증: JWT Bearer (app/auth.py). dev 환경에서는 `X-Dev-User` 스텁도 통한다 —
provider='dev' 사용자로 취급한다. 운영은 카카오 로그인으로 받은 JWT 만 받는다.

정치적 중립성 주의(`docs/01_기획.md` 7절): 반응 수치로 정렬·순위를 노출하면
특정 정당·법안에 유리해 보일 수 있다. 이 API는 집계만 돌려주고 정렬은 하지 않는다.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import CurrentUser
from app.config import get_settings
from app.db import SessionDep
from app.models import Reaction, ReactionCount
from app.models.enums import ItemType
from app.ratelimit import check_rate_limit
from app.schemas.items import ReactionCounts, ReactionIn, ReactionOut


def _require_enabled() -> None:
    """운영에서는 로그인이 붙기 전까지 끈다 (REACTIONS_ENABLED, config.reactions_on)."""
    if not get_settings().reactions_on:
        raise HTTPException(403, "좋아요/싫어요는 로그인 기능과 함께 열립니다.")


router = APIRouter(
    prefix="/api/reactions", tags=["reactions"], dependencies=[Depends(_require_enabled)]
)

_RATE_LIMIT = 30  # 분당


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
async def react(session: SessionDep, payload: ReactionIn, user: CurrentUser) -> ReactionOut:
    """1인 1표. `reaction=0` 은 취소다."""
    if payload.reaction not in (1, -1, 0):
        raise HTTPException(400, "reaction 은 1(좋아요) / -1(싫어요) / 0(취소) 중 하나입니다.")

    check_rate_limit(f"react:{user.id}", _RATE_LIMIT)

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
async def my_reactions(session: SessionDep, user: CurrentUser) -> list[ReactionOut]:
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
