from __future__ import annotations

import calendar as _calendar
from datetime import date

from fastapi import APIRouter, HTTPException, Query

from app import queries
from app.clock import today_kst
from app.curation import build_feed
from app.db import SessionDep
from app.schemas.items import CalendarDay, CalendarOut, UpcomingDay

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
    base = after or today_kst()
    rows = await queries.law_calendar(session, base, date(base.year + 1, 12, 31))
    for day, count in rows:
        if day > base:
            return CalendarDay(date=day, count=count)
    return None


@router.get("/upcoming", response_model=list[UpcomingDay])
async def upcoming_days(
    session: SessionDep,
    after: date | None = Query(None, description="이 날짜 다음부터. 기본값: 오늘"),
    limit: int = Query(4, ge=1, le=10),
) -> list[UpcomingDay]:
    """곧 시행 — 가까운 시행일 `limit` 개와 그날 대표 1건 (피드 첫 게시물과 같은 기준).

    위젯이 날짜마다 하루치 목록을 통째로 받던 것을 대신한다.
    """
    base = after or today_kst()
    rows = await queries.law_calendar(session, base, date(base.year + 1, 12, 31))
    days = [(d, c) for d, c in rows if d > base][:limit]
    if not days:
        return []
    # 날짜마다 따로 부르면 조회가 4배 — 첫날~마지막 날을 한 번에 받아 나눈다.
    # 이어지는 시행일이라 사이에 다른 날은 없다
    by_day: dict[date, list] = {}
    for item in await queries.laws_effective_between(session, days[0][0], days[-1][0]):
        by_day.setdefault(item.fact.effective_date, []).append(item)
    out: list[UpcomingDay] = []
    for day, count in days:
        posts, bundles = build_feed(by_day.get(day, []))
        top = posts[0].item if posts else next((b.items[0] for b in bundles if b.items), None)
        out.append(
            UpcomingDay(
                date=day,
                count=count,
                title=(top.ai.easy_name if top.ai else top.fact.official_name) if top else None,
                law_id=top.fact.law_id if top else None,
            )
        )
    return out


@router.get("/{year}/{month}", response_model=CalendarOut)
async def month_calendar_path(session: SessionDep, year: int, month: int) -> CalendarOut:
    if not 1 <= month <= 12:
        raise HTTPException(400, "month 는 1~12 입니다.")
    return await month_calendar(session, year=year, month=month, type="law")
