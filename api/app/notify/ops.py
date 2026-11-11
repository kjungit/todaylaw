"""배치 운영 보고 — 관리자 텔레그램 DM.

배치는 Cloud Run Job 으로 단발 실행돼 결과가 로그와 sync_runs 에만 남는다.
'배치가 조용히 죽는 것' 이 최대 운영 리스크라(.docs/00 10절), 실행 결과를 관리자에게 바로 보낸다.

    ✅ 배치 완료 (all) · 3분 12초
    [law_sync] 수집 120 · 반영 118 · 실패 0

TELEGRAM_OPS_REPORT 로 범위를 고른다 — all(매 실행) / problems(실패·한도 소진 때만) / off.
발송 실패는 배치 결과에 영향을 주지 않는다 (예외 없이 False).
"""

from __future__ import annotations

import logging

from app.config import Settings
from app.ingest.jobs import JobResult
from app.notify.telegram import Telegram, _e
from app.redact import redact

log = logging.getLogger(__name__)

ERROR_LIMIT = 500
QUOTA_MARK = "한도 소진"  # jobs.ai_summary 가 남기는 메모


def _elapsed(seconds: float) -> str:
    minutes, sec = divmod(int(seconds), 60)
    return f"{minutes}분 {sec}초" if minutes else f"{sec}초"


def is_problem(
    reports: list[tuple[str, JobResult]],
    error: BaseException | None,
    warnings: list[str] | None = None,
) -> bool:
    if error is not None or warnings:
        return True
    return any(
        result.failed or any(QUOTA_MARK in note for note in result.notes) for _, result in reports
    )


def run_report(
    job: str,
    reports: list[tuple[str, JobResult]],
    *,
    error: BaseException | None = None,
    elapsed: float = 0.0,
    warnings: list[str] | None = None,
) -> str:
    """warnings: 잡 결과 밖의 경고 (실데이터 보호로 중단, revalidate 실패 등)."""
    if error is not None:
        head = "❌ 배치 실패"
    elif is_problem(reports, None, warnings):
        head = "⚠️ 배치 완료 (확인 필요)"
    else:
        head = "✅ 배치 완료"
    lines = [f"{head} ({_e(job)}) · {_elapsed(elapsed)}"]
    for name, result in reports:
        lines.append(
            f"[{_e(name)}] 수집 {result.fetched} · 반영 {result.upserted} · 실패 {result.failed}"
        )
        lines.extend(f"  · {_e(redact(note))}" for note in result.notes)
    lines.extend(f"⚠️ {_e(redact(note))}" for note in warnings or [])
    if error is not None:
        message = redact(f"{type(error).__name__}: {error}")
        if len(message) > ERROR_LIMIT:
            message = message[:ERROR_LIMIT] + "…"
        lines += ["", _e(message)]
    return "\n".join(lines)


async def send_ops_report(
    telegram: Telegram,
    settings: Settings,
    text: str,
    *,
    problem: bool,
) -> bool:
    if settings.telegram_ops_report == "off":
        return False
    if settings.telegram_ops_report == "problems" and not problem:
        return False
    if settings.telegram_admin_chat_id is None:
        log.info("TELEGRAM_ADMIN_CHAT_ID 미설정 → 운영 보고 생략")
        return False
    return await telegram.send_message(settings.telegram_admin_chat_id, text) is not None
