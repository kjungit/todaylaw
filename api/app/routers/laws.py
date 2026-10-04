from __future__ import annotations

from datetime import date, timedelta

from fastapi import APIRouter, HTTPException, Query

from app import queries
from app.curation import build_feed, split_day
from app.db import SessionDep
from app.routers.common import Period, check_range, resolve_period
from app.schemas.items import DateGroup, DeptOut, DeptSummary, LawDay, LawDetail, LawItem, Shortcut

router = APIRouter(prefix="/api/laws", tags=["laws"])


@router.get("/effective/today", response_model=list[LawItem])
async def effective_today(session: SessionDep) -> list[LawItem]:
    """오늘부터 시행되는 법."""
    today = date.today()
    return await queries.laws_effective_between(session, today, today)


@router.get("/day", response_model=LawDay)
async def day(
    session: SessionDep,
    date_: date | None = Query(None, alias="date", description="기본값: 오늘"),
    dept: str | None = Query(None, description="소관부처코드"),
) -> LawDay:
    """하루치 시행 목록 — 홈의 주 표현.

    법률을 앞에 두고, 같은 날 모법이 함께 시행되는 하위법령과 직제 규정은 `folded` 로 접는다.
    """
    target = date_ or date.today()
    items = await queries.laws_effective_between(session, target, target, dept_code=dept)
    main, folded = split_day(items)
    posts, bundles = build_feed(items)
    return LawDay(
        date=target, total=len(items), main=main, folded=folded, posts=posts, bundles=bundles
    )


# 홈 바로가기: 오늘 / 3일 후 / 일주일 후 (docs/06 4절)
SHORTCUT_OFFSETS = (0, 3, 7)


@router.get("/shortcuts", response_model=list[Shortcut])
async def shortcuts(
    session: SessionDep,
    date_: date | None = Query(None, alias="date", description="기준일. 기본값: 오늘"),
) -> list[Shortcut]:
    base = date_ or date.today()
    rows = await queries.law_calendar(
        session, base, base + timedelta(days=max(SHORTCUT_OFFSETS))
    )
    counts = dict(rows)
    return [
        Shortcut(offset=offset, date=day_, count=counts.get(day_, 0))
        for offset in SHORTCUT_OFFSETS
        for day_ in [base + timedelta(days=offset)]
    ]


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
    check_range(from_, to)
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


@router.get("/departments/summary", response_model=list[DeptSummary])
async def department_summary(
    session: SessionDep,
    date_: date | None = Query(None, alias="date", description="기준일. 기본값: 오늘"),
) -> list[DeptSummary]:
    """부처 목록 — 이번 달 시행 많은 순, 부처마다 최근·다음 시행 1건."""
    return await queries.department_summaries(session, date_ or date.today())


@router.get("/{law_id}", response_model=LawDetail)
async def detail(law_id: str, session: SessionDep) -> LawDetail:
    item = await queries.law_detail(session, law_id)
    if item is None:
        raise HTTPException(404, f"법령을 찾을 수 없습니다: {law_id}")
    return item
