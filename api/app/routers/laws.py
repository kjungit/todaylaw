from __future__ import annotations

from datetime import date

from fastapi import APIRouter, HTTPException, Query

from app import queries
from app.db import SessionDep
from app.routers.common import Period, resolve_period
from app.schemas.items import DateGroup, DeptOut, LawDetail, LawItem

router = APIRouter(prefix="/api/laws", tags=["laws"])


@router.get("/effective/today", response_model=list[LawItem])
async def effective_today(session: SessionDep) -> list[LawItem]:
    """오늘부터 시행되는 법."""
    today = date.today()
    return await queries.laws_effective_between(session, today, today)


@router.get("/effective", response_model=list[LawItem])
async def effective_range(
    session: SessionDep,
    from_: date | None = Query(None, alias="from"),
    to: date | None = None,
    period: Period | None = None,
    dept: str | None = Query(None, description="소관부처코드"),
) -> list[LawItem]:
    """기간별 시행 법령. `period` 를 주면 from/to 보다 우선한다."""
    if period:
        from_, to = resolve_period(period)
    if from_ is None or to is None:
        raise HTTPException(400, "from/to 또는 period 중 하나는 필요합니다.")
    if from_ > to:
        raise HTTPException(400, "from 이 to 보다 늦습니다.")
    return await queries.laws_effective_between(session, from_, to, dept_code=dept)


@router.get("/effective/grouped", response_model=list[DateGroup])
async def effective_grouped(
    session: SessionDep,
    period: Period = "month",
    dept: str | None = Query(None, description="소관부처코드"),
) -> list[DateGroup]:
    """날짜별로 묶은 목록.

    시행일은 매월 1일에 몰리는 경향이 강해서 히트맵만으로는 정보량이 부족하다.
    날짜별 리스트를 주(主) 표현으로 쓰기 위한 엔드포인트다.
    """
    start, end = resolve_period(period)
    items = await queries.laws_effective_between(session, start, end, dept_code=dept)
    grouped: dict[date, list[LawItem]] = {}
    for item in items:
        grouped.setdefault(item.fact.effective_date, []).append(item)
    return [
        DateGroup(date=day, count=len(rows), items=rows) for day, rows in sorted(grouped.items())
    ]


@router.get("/departments", response_model=list[DeptOut])
async def departments(session: SessionDep) -> list[DeptOut]:
    rows = await queries.law_departments(session)
    return [DeptOut(dept_code=code, dept_name=name, count=count) for code, name, count in rows]


@router.get("/{law_id}", response_model=LawDetail)
async def detail(law_id: str, session: SessionDep) -> LawDetail:
    item = await queries.law_detail(session, law_id)
    if item is None:
        raise HTTPException(404, f"법령을 찾을 수 없습니다: {law_id}")
    return item
