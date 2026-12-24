from __future__ import annotations

from datetime import date

from fastapi import APIRouter, HTTPException, Query

from app import assembly_queries, queries
from app.clock import today_kst
from app.db import SessionDep
from app.routers.common import Period, check_range, resolve_period
from app.schemas.items import (
    BillCounts,
    BillDetail,
    BillItem,
    DateGroup,
    NoticesOut,
    PassedOut,
)

router = APIRouter(prefix="/api/bills", tags=["bills"])


async def bill_anchor(session) -> date:
    """'이번 주 · 이번 달'의 기준일 — 오늘이 아니라 데이터가 들어온 가장 최근 발의일.

    국회 오픈 API 는 그날 발의분을 다음 날 아침에야 내려준다(금요일분은 일요일). 오늘로 범위를
    잡으면
    월요일 하루 종일 '이번 주 0건', 매달 1일엔 '이번 달 0건'이 된다. 그때는 지난주 · 지난달을 보여
    준다.
    """
    today = today_kst()
    return await queries.latest_bill_date(session, today) or today


@router.get("/today", response_model=list[BillItem])
async def proposed_today(session: SessionDep) -> list[BillItem]:
    """오늘 발의된 법안."""
    today = today_kst()
    return await queries.bills_proposed_between(session, today, today)


@router.get("", response_model=list[BillItem])
async def proposed_range(
    session: SessionDep,
    from_: date | None = Query(None, alias="from"),
    to: date | None = None,
    period: Period | None = None,
) -> list[BillItem]:
    if period:
        from_, to = resolve_period(period, await bill_anchor(session))
    if from_ is None or to is None:
        raise HTTPException(400, "from/to 또는 period 중 하나는 필요합니다.")
    check_range(from_, to)
    return await queries.bills_proposed_between(session, from_, to)


@router.get("/grouped", response_model=list[DateGroup])
async def proposed_grouped(
    session: SessionDep,
    period: Period = "month",
    offset: int = Query(0, ge=0, description="최신순 법안 목록에서 건너뛸 수"),
    limit: int | None = Query(None, ge=1, le=500, description="이만큼만. 날짜 묶음은 그 안에서"),
) -> list[DateGroup]:
    """발의일별 묶음 (최신 날짜 먼저). `count` 는 잘라도 그날 전체 건수다. 기간은 bill_anchor 기준.
    """
    start, end = resolve_period(period, await bill_anchor(session))
    items = await queries.bills_proposed_between(session, start, end, offset=offset, limit=limit)
    totals = dict(await queries.bill_calendar(session, start, end))
    grouped: dict[date, list[BillItem]] = {}
    for item in items:
        grouped.setdefault(item.fact.propose_date, []).append(item)
    return [
        DateGroup(date=day, count=totals.get(day, len(rows)), items=rows)
        for day, rows in sorted(grouped.items(), reverse=True)
    ]


@router.get("/counts", response_model=BillCounts)
async def counts(session: SessionDep) -> BillCounts:
    """오늘 · 이번주 · 이번달 발의 건수만 — 홈 '발의' 탭의 바로가기 줄. 주 · 달은 bill_anchor 기준.
    """
    today = today_kst()
    latest = await queries.latest_bill_date(session, today)
    week_start, _ = resolve_period("week", latest or today)
    month_start, _ = resolve_period("month", latest or today)
    rows = dict(await queries.bill_calendar(session, min(week_start, month_start), today))
    latest_count = rows.get(latest, 0) if latest else 0
    if latest and latest not in rows:  # 이번 달·주보다 이전이면 따로 센다
        latest_count = dict(await queries.bill_calendar(session, latest, latest)).get(latest, 0)
    return BillCounts(
        today=rows.get(today, 0),
        week=sum(n for d, n in rows.items() if d >= week_start),
        month=sum(n for d, n in rows.items() if d >= month_start),
        latest_date=latest,
        latest_count=latest_count,
    )


@router.get("/latest", response_model=DateGroup | None)
async def latest_day(
    session: SessionDep,
    offset: int = Query(0, ge=0),
    limit: int | None = Query(None, ge=1, le=500),
) -> DateGroup | None:
    """가장 최근 발의일의 법안 전부.

    국회 오픈 API 는 그날 발의분을 다음 날에야 내려준다(의안정보시스템에는 당일 등록).
    아침 화면에 '오늘 발의 0건'만 보이지 않게, 홈과 발의 목록의 첫 탭은 이 날짜를 쓴다.
    """
    latest = await queries.latest_bill_date(session, today_kst())
    if latest is None:
        return None
    items = await queries.bills_proposed_between(
        session, latest, latest, offset=offset, limit=limit
    )
    total = dict(await queries.bill_calendar(session, latest, latest)).get(latest, len(items))
    return DateGroup(date=latest, count=total, items=items)


@router.get("/passed", response_model=PassedOut)
async def passed(
    session: SessionDep,
    offset: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=200),
) -> PassedOut:
    """본회의를 통과한 법안 — 처리일별 묶음 (최신 먼저), 표결 합계 포함."""
    return await assembly_queries.passed_bills(session, offset=offset, limit=limit)


@router.get("/notices", response_model=NoticesOut)
async def notices(
    session: SessionDep,
    offset: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=200),
) -> NoticesOut:
    """국회가 의견을 받는 중인 입법예고 — 마감일별 묶음 (가까운 마감 먼저)."""
    return await assembly_queries.open_notices(session, today_kst(), offset=offset, limit=limit)


@router.get("/{bill_id}", response_model=BillDetail)
async def detail(bill_id: str, session: SessionDep) -> BillDetail:
    item = await queries.bill_detail(session, bill_id)
    if item is None:
        raise HTTPException(404, f"의안을 찾을 수 없습니다: {bill_id}")
    return item
