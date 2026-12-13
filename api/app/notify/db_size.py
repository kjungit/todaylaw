"""DB 용량 감시 — Supabase 무료 한도(500MB)에 가까워지면 운영 보고에 경고를 남긴다.

비교표(law_article_diffs)가 대부분을 차지하고 1년에 약 120MB씩 는다(실측 추정, DEVELOPMENT.md
"DB 용량"). 한도를 넘으면 Supabase 가 쓰기를 막으므로 미리 알아야 한다.
"""

from __future__ import annotations

import logging

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

log = logging.getLogger(__name__)

WARN_RATIO = 0.8
MB = 1024 * 1024


def size_warning(size_bytes: int, limit_mb: int) -> str | None:
    if limit_mb <= 0 or size_bytes < limit_mb * MB * WARN_RATIO:
        return None
    used = size_bytes / MB
    return (
        f"DB 용량 {used:.0f}MB / 한도 {limit_mb}MB ({used / limit_mb:.0%})"
        " — 정리하거나 요금제를 올리세요"
    )


async def check_db_size(session: AsyncSession, limit_mb: int) -> tuple[int | None, str | None]:
    """(현재 크기, 경고). 조회에 실패해도 배치는 계속한다."""
    try:
        size = await session.scalar(text("SELECT pg_database_size(current_database())"))
    except Exception as exc:  # noqa: BLE001
        log.warning("DB 용량 조회 실패: %s", exc)
        return None, None
    return size, size_warning(int(size), limit_mb)
