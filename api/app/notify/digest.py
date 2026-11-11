"""텔레그램 아침 요약 잡 + 관리자 선별 처리 (.docs/07 11절).

    uv run python -m app.ingest.run --job telegram_digest      # 매일 08:00 (요약 완료 후)

1. 채널에 '오늘 시행' 요약 1건 (법률 위주 10건 + 전체 보기 링크). 0건이면 보내지 않는다.
2. 관리자 DM 에 후보 목록 + 인라인 '발송' 버튼.
3. 관리자가 버튼을 누르면 웹훅(routers/telegram.py)이 publish() 를 호출해
   캡처 이미지와 함께 채널에 올린다.

중복 발송 방지: law_versions.posted_at 이 NULL 인 건만 대상이고, 발송 직전에
`UPDATE … WHERE posted_at IS NULL RETURNING` 으로 선점한다 —
배치 재실행이나 버튼 중복 탭에도 한 번만 나간다.
"""

from __future__ import annotations

from datetime import date

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.clock import today_kst
from app.config import Settings
from app.ingest.jobs import JobResult, run_tracked
from app.models import AISummary, Law, LawVersion
from app.models.enums import ItemType
from app.notify.telegram import (
    PostItem,
    Telegram,
    candidates_message,
    capture_url,
    digest_text,
    post_caption,
)


async def load_items(
    session: AsyncSession,
    *,
    day: date | None = None,
    version_id: int | None = None,
    unposted_only: bool = False,
) -> list[PostItem]:
    stmt = (
        select(LawVersion, Law, AISummary)
        .join(Law, Law.law_id == LawVersion.law_id)
        .outerjoin(
            AISummary,
            (AISummary.target_type == ItemType.law) & (AISummary.target_id == Law.law_id),
        )
        .order_by(LawVersion.effective_date, Law.name, AISummary.created_at.desc())
    )
    if day is not None:
        stmt = stmt.where(LawVersion.effective_date == day)
    if version_id is not None:
        stmt = stmt.where(LawVersion.id == version_id)
    if unposted_only:
        stmt = stmt.where(LawVersion.posted_at.is_(None))

    items: dict[int, PostItem] = {}
    for version, law, summary in await session.execute(stmt):
        if version.id in items:
            continue  # 요약이 prompt_version 별로 여러 개면 최신 하나만
        items[version.id] = PostItem(
            version_id=version.id,
            law_id=law.law_id,
            official_name=law.name,
            law_type=law.law_type,
            dept_name=law.dept_name,
            effective_date=version.effective_date,
            easy_name=summary.easy_name if summary else None,
            one_liner=summary.one_liner if summary else None,
            is_current=version.is_current,
        )
    return list(items.values())


async def telegram_digest(
    session: AsyncSession,
    telegram: Telegram,
    settings: Settings,
    day: date | None = None,
) -> JobResult:
    day = day or today_kst()
    async with run_tracked(session, "telegram_digest") as tracker:
        result = tracker.result
        items = await load_items(session, day=day)
        result.fetched = len(items)
        if not items:
            result.notes.append(f"{day}: 시행 0건 → 발송하지 않음")
            await session.commit()
            return result

        if await telegram.send_message(
            settings.telegram_channel_id, digest_text(day, items, settings.site_url)
        ):
            result.upserted += 1
        else:
            result.failed += 1  # 로그는 클라이언트가 남겼다. 본 서비스엔 영향 없음.

        candidates = await load_items(session, day=day, unposted_only=True)
        if settings.telegram_admin_chat_id is None:
            result.notes.append("TELEGRAM_ADMIN_CHAT_ID 미설정 → 선별 DM 생략")
        elif candidates:
            text, keyboard = candidates_message(day, candidates)
            if await telegram.send_message(settings.telegram_admin_chat_id, text, keyboard):
                result.upserted += 1
            else:
                result.failed += 1
        await session.commit()
        return result


async def publish(
    session: AsyncSession, telegram: Telegram, settings: Settings, version_id: int
) -> str:
    """관리자가 고른 한 건을 채널에 올린다. 결과: posted / already_posted / not_found / failed."""
    claimed = await session.scalar(
        update(LawVersion)
        .where(LawVersion.id == version_id, LawVersion.posted_at.is_(None))
        .values(is_featured=True, featured_at=func.now(), posted_at=func.now())
        .returning(LawVersion.id)
    )
    if claimed is None:
        exists = await session.scalar(select(LawVersion.id).where(LawVersion.id == version_id))
        await session.rollback()
        return "already_posted" if exists else "not_found"
    await session.commit()  # 선점을 먼저 확정한다 — 동시 탭이 와도 한 번만 나간다

    items = await load_items(session, version_id=version_id)
    item = items[0]
    sent = await telegram.send_photo(
        settings.telegram_channel_id,
        capture_url(settings.site_url, item.law_id),
        post_caption(item, today_kst(), settings.site_url),
    )
    if sent is None:
        # 발송 실패 → 선점을 풀어 다시 누를 수 있게 한다 (선별 기록 is_featured 는 남긴다)
        await session.execute(
            update(LawVersion).where(LawVersion.id == version_id).values(posted_at=None)
        )
        await session.commit()
        return "failed"
    return "posted"
