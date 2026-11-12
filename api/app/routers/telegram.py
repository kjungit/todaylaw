"""텔레그램 웹훅 — 관리자 선별 버튼 콜백 (.docs/07 11절, .docs/09 6절).

보안: (1) setWebhook 의 secret_token 을 헤더로 대조하고, (2) 콜백 발신자가 관리자 chat_id 인지
확인한다. 둘 중 하나라도 빠지면 누구나 채널에 포스팅할 수 있다.
"""

from __future__ import annotations

import hmac
from typing import Annotated, Any

from fastapi import APIRouter, Body, Depends, Header, HTTPException

from app.config import get_settings
from app.db import SessionDep
from app.notify.digest import publish
from app.notify.telegram import POST_CALLBACK, Telegram, mark_posted, telegram_dependency

router = APIRouter(prefix="/api/telegram", tags=["telegram"])

_ANSWER = {
    "posted": "채널에 발송했습니다",
    "already_posted": "이미 발송된 법령입니다",
    "not_found": "대상을 찾을 수 없습니다",
    "failed": "발송 실패 — 다시 눌러 주세요",
}


@router.post("/webhook", include_in_schema=False)
async def webhook(
    update: Annotated[dict[str, Any], Body()],
    session: SessionDep,
    telegram: Annotated[Telegram, Depends(telegram_dependency)],
    secret: Annotated[str | None, Header(alias="X-Telegram-Bot-Api-Secret-Token")] = None,
) -> dict[str, str]:
    settings = get_settings()
    expected = settings.telegram_webhook_secret
    if not expected or not secret or not hmac.compare_digest(secret, expected):
        raise HTTPException(403, "invalid secret")
    if settings.is_prod and settings.telegram_mode == "stub":
        # stub 은 발송 없이 성공을 돌려준다 — 운영에서 받으면 '발송됨'만 찍히고 채널엔 안 나간다
        raise HTTPException(503, "TELEGRAM_MODE=stub")

    callback = update.get("callback_query")
    if not callback:
        return {"status": "ignored"}  # 일반 메시지 등은 처리하지 않는다

    sender = (callback.get("from") or {}).get("id")
    if settings.telegram_admin_chat_id is None or sender != settings.telegram_admin_chat_id:
        raise HTTPException(403, "not admin")

    data = callback.get("data") or ""
    if not data.startswith(POST_CALLBACK):
        await telegram.answer_callback(callback["id"], "처리할 수 없는 버튼입니다")
        return {"status": "ignored"}
    try:
        version_id = int(data.removeprefix(POST_CALLBACK))
    except ValueError:
        raise HTTPException(400, "bad callback data") from None

    result = await publish(session, telegram, settings, version_id)
    await telegram.answer_callback(callback["id"], result.answer(_ANSWER[result.status]))

    message = callback.get("message") or {}
    if result.status in ("posted", "already_posted") and message.get("message_id"):
        keyboard = mark_posted(message.get("reply_markup"), data)
        await telegram.edit_reply_markup(message["chat"]["id"], message["message_id"], keyboard)
    return {"status": result.status, **{k: str(v) for k, v in result.channels.items()}}
