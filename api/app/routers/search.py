"""검색 — 법령명 · 약칭 · 쉬운 이름 · 의안명."""

from __future__ import annotations

from fastapi import APIRouter, Query

from app import queries
from app.clock import today_kst
from app.db import SessionDep
from app.schemas.items import SearchOut

router = APIRouter(prefix="/api/search", tags=["search"])


@router.get("", response_model=SearchOut)
async def search(
    session: SessionDep,
    q: str = Query(..., min_length=1, max_length=50),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0, le=10_000),
) -> SearchOut:
    """띄어쓰기는 무시한다. 정확히 일치 → 앞부분 일치 → 포함 순, 같으면 최근 날짜 순."""
    if not q.split():
        return SearchOut(q="", law_total=0, bill_total=0)
    return await queries.search(session, q, limit, today_kst(), offset)
