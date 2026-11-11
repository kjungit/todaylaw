from __future__ import annotations

from datetime import date, timedelta

from fastapi import APIRouter, HTTPException, Query

from app import queries
from app.clock import today_kst
from app.curation import build_feed
from app.db import SessionDep
from app.routers.common import Period, check_range, resolve_period
from app.schemas.items import DateGroup, DeptOut, DeptSummary, LawDay, LawDetail, LawItem, Shortcut

router = APIRouter(prefix="/api/laws", tags=["laws"])


@router.get("/effective/today", response_model=list[LawItem])
async def effective_today(session: SessionDep) -> list[LawItem]:
    """오늘부터 시행되는 법."""
    today = today_kst()
    return await queries.laws_effective_between(session, today, today)


@router.get("/day", response_model=LawDay)
async def day(
    session: SessionDep,
    date_: date | None = Query(None, alias="date", description="기본값: 오늘"),
    dept: str | None = Query(None, description="소관부처코드"),
    limit: int | None = Query(
        None, ge=1, le=500, description="게시물 · 묶음 항목을 앞에서 이만큼만. 곁가지 위젯용"
    ),
) -> LawDay:
    """하루치 시행 목록 — 홈의 주 표현.

    법률을 앞에 두고, 같은 날 모법이 함께 시행되는 하위법령은 답글(`children`), 타법개정과
    직제 규정은 묶음(`bundles`)으로 접는다. `total` 은 자르기 전 전체 건수다.
    """
    target = date_ or today_kst()
    items = await queries.laws_effective_between(session, target, target, dept_code=dept)
    posts, bundles = build_feed(items)
    if limit is not None:
        posts = posts[:limit]
        for bundle in bundles:
            bundle.items = bundle.items[:limit]
    return LawDay(date=target, total=len(items), posts=posts, bundles=bundles)


# 홈 바로가기: 오늘 / 3일 후 / 일주일 후 (.docs/06 4절)
SHORTCUT_OFFSETS = (0, 3, 7)


@router.get("/shortcuts", response_model=list[Shortcut])
async def shortcuts(
    session: SessionDep,
    date_: date | None = Query(None, alias="date", description="기준일. 기본값: 오늘"),
) -> list[Shortcut]:
    base = date_ or today_kst()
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
    from_: date | None = Query(None, alias="from", description="주면 period 대신"),
    to: date | None = None,
    per_day: int | None = Query(
        None, ge=1, le=100, description="날짜마다 앞에서 이만큼만 (법률 먼저). count 는 전체"
    ),
    dept: str | None = Query(None, description="소관부처코드"),
) -> list[DateGroup]:
    """날짜별로 묶은 목록.

    시행일은 매월 1일에 몰리는 경향이 강해서 히트맵만으로는 정보량이 부족하다.
    날짜별 리스트를 주(主) 표현으로 쓰기 위한 엔드포인트다. 캘린더처럼 날짜마다 몇 건만
    보여 주는 화면은 `per_day` 로 자른다 — 한 달 전체(1일에만 수백 건)를 받을 필요가 없다.
    """
    if from_ is not None and to is not None:
        start, end = from_, to
        check_range(start, end)
    else:
        start, end = resolve_period(period)
    items = await queries.laws_effective_between(session, start, end, dept_code=dept)
    grouped: dict[date, list[LawItem]] = {}
    for item in items:
        grouped.setdefault(item.fact.effective_date, []).append(item)
    out: list[DateGroup] = []
    for day, rows in sorted(grouped.items()):
        shown = rows
        if per_day is not None:
            # 법률을 앞으로 (같은 종류 안에서는 이름순 유지)
            shown = sorted(rows, key=lambda item: item.fact.law_type != "법률")[:per_day]
        out.append(DateGroup(date=day, count=len(rows), items=shown))
    return out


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
    return await queries.department_summaries(session, date_ or today_kst())


@router.get("/{law_id}", response_model=LawDetail)
async def detail(law_id: str, session: SessionDep) -> LawDetail:
    item = await queries.law_detail(session, law_id)
    if item is None:
        raise HTTPException(404, f"법령을 찾을 수 없습니다: {law_id}")
    return item
