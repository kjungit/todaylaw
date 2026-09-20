"""타입 무관 상세 조회. 프론트 라우팅이 `/{type}/{id}` 하나로 끝나도록."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app import queries
from app.db import SessionDep
from app.models.enums import ItemType
from app.schemas.items import BillDetail, LawDetail

router = APIRouter(prefix="/api/items", tags=["items"])


@router.get("/{item_type}/{item_id}", response_model=LawDetail | BillDetail)
async def detail(session: SessionDep, item_type: ItemType, item_id: str):
    if item_type is ItemType.law:
        item = await queries.law_detail(session, item_id)
    else:
        item = await queries.bill_detail(session, item_id)
    if item is None:
        raise HTTPException(404, f"{item_type.value} 를 찾을 수 없습니다: {item_id}")
    return item
