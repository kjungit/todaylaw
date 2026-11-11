"""조회수 — 익명 일 단위 집계와 '지금 많이 보는 법' 목록.

개인 식별자는 저장하지 않는다. 레이트리밋 키로 IP 를 쓰지만 메모리에만 잠깐
남고 DB 에는 (대상, 날짜, 횟수)만 쌓인다 → 개인정보처리방침 변경 불필요.

정책(.docs/10_정책.md): 반응수(좋아요) 순위는 금지, 조회수 기반 목록은 허용.
"""

from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Query, Request
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.clock import today_kst
from app.db import SessionDep
from app.models import Bill, Law, ViewCount
from app.models.enums import ItemType
from app.ratelimit import check_rate_limit
from app.schemas.items import PopularItem, PopularOut, ViewIn

router = APIRouter(prefix="/api", tags=["views"])

_RATE_LIMIT = 60  # 분당 — 한 사람이 1분에 60건을 '읽을' 수는 없다


def _client_ip(request: Request) -> str:
    # Cloud Run 프런트는 클라이언트가 보낸 X-Forwarded-For 뒤에 실제 접속 IP 를 덧붙인다.
    # 첫 값은 누구나 임의로 넣을 수 있어 그걸 키로 쓰면 헤더만 바꿔 가며 한도를 무한히 피한다
    # (→ '많이 보는 법' 순위 조작). 프록시가 붙인 마지막 값만 믿는다.
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.rsplit(",", 1)[-1].strip()
    return request.client.host if request.client else "unknown"


@router.post("/views", status_code=204)
async def record_view(session: SessionDep, payload: ViewIn, request: Request) -> None:
    """조회 비콘. 브라우저가 기다리지 않는 fire-and-forget 이라 본문 없이 204."""
    check_rate_limit(f"view:{_client_ip(request)}", _RATE_LIMIT)

    model = Law if payload.target_type == ItemType.law else Bill
    if await session.get(model, payload.target_id) is None:
        return  # 없는 대상은 조용히 무시 — 쓰레기 행으로 테이블을 더럽히지 않는다

    await session.execute(
        pg_insert(ViewCount)
        .values(
            target_type=payload.target_type,
            target_id=payload.target_id,
            day=today_kst(),
            count=1,
        )
        .on_conflict_do_update(
            index_elements=[ViewCount.target_type, ViewCount.target_id, ViewCount.day],
            set_={"count": ViewCount.count + 1},
        )
    )
    await session.commit()


async def _top(
    session: AsyncSession, target_type: ItemType, since, limit: int
) -> list[PopularItem]:
    model = Law if target_type == ItemType.law else Bill
    id_col = Law.law_id if target_type == ItemType.law else Bill.bill_id
    total = func.sum(ViewCount.count).label("views")
    rows = await session.execute(
        select(ViewCount.target_id, model.name, total)
        .join(model, id_col == ViewCount.target_id)
        .where(ViewCount.target_type == target_type, ViewCount.day >= since)
        .group_by(ViewCount.target_id, model.name)
        .order_by(total.desc(), ViewCount.target_id)
        .limit(limit)
    )
    return [PopularItem(id=target_id, title=name, views=views) for target_id, name, views in rows]


@router.get("/popular", response_model=PopularOut)
async def popular(
    session: SessionDep,
    days: int = Query(7, ge=1, le=30),
    limit: int = Query(5, ge=1, le=10),
) -> PopularOut:
    """최근 N일 조회수 상위 — 응답 캐시(CACHED_PATHS) 대상이라 60초 단위로 갱신된다."""
    since = today_kst() - timedelta(days=days - 1)
    return PopularOut(
        laws=await _top(session, ItemType.law, since, limit),
        bills=await _top(session, ItemType.bill, since, limit),
    )
