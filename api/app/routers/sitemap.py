from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter
from sqlalchemy import func, select

from app import queries
from app.clock import today_kst
from app.db import SessionDep
from app.models import Bill, LawVersion
from app.schemas.items import SitemapBill, SitemapLaw, SitemapOut

router = APIRouter(prefix="/api/sitemap", tags=["meta"])

# 지난 1년 ~ 앞으로 석 달의 시행 법령 · 날짜, 지난 1년의 발의 법안 (주소 5만 개 제한 안쪽)
PAST_DAYS = 365
AHEAD_DAYS = 90


@router.get("", response_model=SitemapOut)
async def sitemap(session: SessionDep) -> SitemapOut:
    """검색엔진 사이트맵 재료 — 주소만. 목록 API 로 전체 항목을 받던 것을 대신한다.

    법령은 `law_id` 당 한 줄 (기간 안 버전이 여럿이면 가장 늦은 시행일). 예전에는 버전마다
    한 줄이라 같은 주소가 겹쳤다.
    """
    today = today_kst()
    start, end = today - timedelta(days=PAST_DAYS), today + timedelta(days=AHEAD_DAYS)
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
    bill_rows = await session.execute(
        select(Bill.bill_id, Bill.propose_date)
        .where(Bill.propose_date.between(start, today))
        .order_by(Bill.propose_date.desc(), Bill.bill_id)
    )
    return SitemapOut(
        laws=laws,
        dates=[day for (day,) in date_rows],
        bills=[SitemapBill(bill_id=bill_id, propose_date=day) for bill_id, day in bill_rows],
        depts=sorted(await queries.active_dept_codes(session, today)),
    )
