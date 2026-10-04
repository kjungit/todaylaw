from __future__ import annotations

import calendar as _calendar
from datetime import date

from fastapi import APIRouter, HTTPException, Query

from app import queries
from app.db import SessionDep
from app.schemas.items import CalendarDay, CalendarOut

router = APIRouter(prefix="/api/calendar", tags=["calendar"])


@router.get("", response_model=CalendarOut)
async def month_calendar(
    session: SessionDep,
    year: int = Query(..., ge=1948, le=2100),
    month: int = Query(..., ge=1, le=12),
    type: str = Query("law", pattern="^(law|bill)$"),
) -> CalendarOut:
    """월별 일자별 건수 (히트맵용).

    시행일은 매월 1일에 몰린다. 히트맵 농도만으로는 밋밋하므로 프론트는
    이 건수를 **숫자로 병기**하고, 날짜별 리스트를 주 표현으로 쓴다.
    """
    start = date(year, month, 1)
    end = date(year, month, _calendar.monthrange(year, month)[1])
    if type == "bill":
        rows = await queries.bill_calendar(session, start, end)
    else:
        rows = await queries.law_calendar(session, start, end)
    days = [CalendarDay(date=d, count=c) for d, c in rows]
    return CalendarOut(year=year, month=month, total=sum(d.count for d in days), days=days)


@router.get("/next-effective", response_model=CalendarDay | None)
async def next_effective_day(
    session: SessionDep,
    after: date | None = Query(None, description="이 날짜 다음부터. 기본값: 오늘"),
) -> CalendarDay | None:
    """다음 시행일.

    빈 상태 문구("오늘 시행되는 법은 없습니다. 다음 시행일은 9월 25일입니다.")에 쓴다.
    빈 화면에서 다음 행동을 알려주기 위한 것.
    """
    base = after or date.today()
    rows = await queries.law_calendar(session, base, date(base.year + 1, 12, 31))
    for day, count in rows:
        if day > base:
            return CalendarDay(date=day, count=count)
    return None


@router.get("/{year}/{month}", response_model=CalendarOut)
async def month_calendar_path(session: SessionDep, year: int, month: int) -> CalendarOut:
    if not 1 <= month <= 12:
        raise HTTPException(400, "month 는 1~12 입니다.")
    return await month_calendar(session, year=year, month=month, type="law")
