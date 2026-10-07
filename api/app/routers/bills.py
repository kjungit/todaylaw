from __future__ import annotations

from datetime import date

from fastapi import APIRouter, HTTPException, Query

from app import queries
from app.db import SessionDep
from app.routers.common import Period, check_range, resolve_period
from app.schemas.items import BillCounts, BillDetail, BillItem, DateGroup

router = APIRouter(prefix="/api/bills", tags=["bills"])


@router.get("/today", response_model=list[BillItem])
async def proposed_today(session: SessionDep) -> list[BillItem]:
    """오늘 발의된 법안."""
    today = date.today()
    return await queries.bills_proposed_between(session, today, today)


@router.get("", response_model=list[BillItem])
async def proposed_range(
    session: SessionDep,
    from_: date | None = Query(None, alias="from"),
    to: date | None = None,
    period: Period | None = None,
) -> list[BillItem]:
    if period:
        from_, to = resolve_period(period)
    if from_ is None or to is None:
        raise HTTPException(400, "from/to 또는 period 중 하나는 필요합니다.")
    check_range(from_, to)
    return await queries.bills_proposed_between(session, from_, to)


@router.get("/grouped", response_model=list[DateGroup])
async def proposed_grouped(session: SessionDep, period: Period = "month") -> list[DateGroup]:
    start, end = resolve_period(period)
    items = await queries.bills_proposed_between(session, start, end)
    grouped: dict[date, list[BillItem]] = {}
    for item in items:
        grouped.setdefault(item.fact.propose_date, []).append(item)
    return [
        DateGroup(date=day, count=len(rows), items=rows)
        for day, rows in sorted(grouped.items(), reverse=True)
    ]


@router.get("/counts", response_model=BillCounts)
async def counts(session: SessionDep) -> BillCounts:
    """오늘 · 이번주 · 이번달 발의 건수만 — 홈 '발의' 탭의 바로가기 줄."""
    week_start, _ = resolve_period("week")
    month_start, _ = resolve_period("month")
    today = date.today()
    rows = dict(await queries.bill_calendar(session, min(week_start, month_start), today))
    return BillCounts(
        today=rows.get(today, 0),
        week=sum(n for d, n in rows.items() if d >= week_start),
        month=sum(n for d, n in rows.items() if d >= month_start),
    )


@router.get("/{bill_id}", response_model=BillDetail)
async def detail(bill_id: str, session: SessionDep) -> BillDetail:
    item = await queries.bill_detail(session, bill_id)
    if item is None:
        raise HTTPException(404, f"의안을 찾을 수 없습니다: {bill_id}")
    return item
