"""타입 무관 상세 조회. 프론트 라우팅이 `/{type}/{id}` 하나로 끝나도록."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, HTTPException, Query

from app import queries
from app.db import SessionDep
from app.models.enums import ItemType
from app.schemas.items import BillDetail, LawDetail

router = APIRouter(prefix="/api/items", tags=["items"])


@router.get("/{item_type}/{item_id}", response_model=LawDetail | BillDetail)
async def detail(
    session: SessionDep,
    item_type: ItemType,
    item_id: str,
    on: date | None = Query(None, description="법령: 이날 시행 버전 (기본: 현행)"),
    diff_offset: int = Query(0, ge=0, description="법령 비교표 시작 행"),
    diff_limit: int | None = Query(None, ge=1, le=500, description="법령 비교표 행 수"),
):
    if item_type is ItemType.law:
        item = await queries.law_detail(
            session, item_id, on=on, diff_offset=diff_offset, diff_limit=diff_limit
        )
    else:
        item = await queries.bill_detail(session, item_id)
    if item is None:
        raise HTTPException(404, f"{item_type.value} 를 찾을 수 없습니다: {item_id}")
    return item
