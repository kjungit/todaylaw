"""국회 청원 — 심사 중 / 처리 완료."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Query

from app import assembly_queries
from app.db import SessionDep
from app.schemas.items import PetitionList

router = APIRouter(prefix="/api/petitions", tags=["petitions"])


@router.get("", response_model=PetitionList)
async def petitions(
    session: SessionDep,
    status: Literal["pending", "done"] = "pending",
    offset: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
) -> PetitionList:
    return await assembly_queries.petitions(
        session, pending=status == "pending", offset=offset, limit=limit
    )
