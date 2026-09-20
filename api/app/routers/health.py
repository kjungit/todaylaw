"""운영 상태.

배치가 조용히 죽으면 사이트는 멀쩡히 뜨면서 어제 데이터를 계속 보여준다.
이게 최대 운영 리스크라, '마지막 동기화 시각'을 API 로 노출하고 프론트 하단에 찍는다.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter
from sqlalchemy import select

from app.config import get_settings
from app.db import SessionDep
from app.models import SyncRun
from app.schemas.items import SyncHealth, SyncStatus

router = APIRouter(prefix="/api/health", tags=["health"])

# 하루 1~2회 배치이므로 36시간 넘게 성공 기록이 없으면 낡은 것으로 본다.
STALE_AFTER = timedelta(hours=36)


@router.get("/sync", response_model=SyncHealth)
async def sync_health(session: SessionDep) -> SyncHealth:
    settings = get_settings()
    runs: list[SyncStatus] = []
    newest_success: datetime | None = None

    for job_name in ("law_sync", "bill_sync", "ai_summary"):
        result = await session.execute(
            select(SyncRun)
            .where(SyncRun.job_name == job_name)
            .order_by(SyncRun.started_at.desc())
            .limit(1)
        )
        run = result.scalar_one_or_none()
        if run is None:
            continue
        runs.append(
            SyncStatus(
                job_name=run.job_name,
                status=run.status,
                started_at=run.started_at,
                finished_at=run.finished_at,
                items_upserted=run.items_upserted or 0,
                items_failed=run.items_failed or 0,
                error_message=run.error_message,
            )
        )
        if run.status in ("success", "partial") and run.finished_at:
            if newest_success is None or run.finished_at > newest_success:
                newest_success = run.finished_at

    stale = newest_success is None or (datetime.now(UTC) - newest_success) > STALE_AFTER
    return SyncHealth(
        data_source=settings.data_source,
        ai_provider=settings.ai_provider,
        runs=runs,
        stale=stale,
    )
