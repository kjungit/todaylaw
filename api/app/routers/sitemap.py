from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter
from sqlalchemy import func, select

from app import queries
from app.clock import today_kst
from app.db import SessionDep
from app.models import Bill, Law, LawVersion
from app.routers.common import resolve_period
from app.schemas.items import SitemapBill, SitemapLaw, SitemapOut

router = APIRouter(prefix="/api/sitemap", tags=["meta"])

# 오늘 기준 앞뒤 이만큼의 시행 법령 · 날짜를 싣는다
WINDOW_DAYS = 90


@router.get("", response_model=SitemapOut)
async def sitemap(session: SessionDep) -> SitemapOut:
    """검색엔진 사이트맵 재료 — 주소만. 목록 API 로 전체 항목을 받던 것을 대신한다.

    법령은 `law_id` 당 한 줄 (기간 안 버전이 여럿이면 가장 늦은 시행일). 예전에는 버전마다
    한 줄이라 같은 주소가 겹쳤다.
    """
    today = today_kst()
    start, end = today - timedelta(days=WINDOW_DAYS), today + timedelta(days=WINDOW_DAYS)
    law_rows = await session.execute(
        select(LawVersion.law_id, func.max(LawVersion.effective_date))
        .where(LawVersion.effective_date.between(start, end))
        .group_by(LawVersion.law_id)
        .order_by(LawVersion.law_id)
    )
    laws = [SitemapLaw(law_id=law_id, effective_date=day) for law_id, day in law_rows]
    date_rows = await session.execute(
        select(LawVersion.effective_date)
        .where(LawVersion.effective_date.between(start, end))
        .group_by(LawVersion.effective_date)
        .order_by(LawVersion.effective_date)
    )
    bill_start, bill_end = resolve_period("month", today)
    bill_rows = await session.execute(
        select(Bill.bill_id, Bill.propose_date)
        .where(Bill.propose_date.between(bill_start, bill_end))
        .order_by(Bill.propose_date.desc(), Bill.bill_id)
    )
    dept_rows = await session.execute(
        select(Law.dept_code)
        .join(LawVersion, LawVersion.law_id == Law.law_id)
        .where(LawVersion.effective_date.between(start, end), Law.dept_code.is_not(None))
        .group_by(Law.dept_code)
        .order_by(Law.dept_code)
    )
    # 공동 소관("1290000,1451000")은 부처마다 화면이 따로라 쪼갠다. 이름을 모르는 코드는
    # 부처 화면이 없다 (부처 목록과 같은 기준 — queries.dept_names)
    names = await queries.dept_names(session)
    depts = sorted({c.strip() for (joined,) in dept_rows for c in joined.split(",")} & set(names))
    return SitemapOut(
        laws=laws,
        dates=[day for (day,) in date_rows],
        bills=[SitemapBill(bill_id=bill_id, propose_date=day) for bill_id, day in bill_rows],
        depts=depts,
    )
