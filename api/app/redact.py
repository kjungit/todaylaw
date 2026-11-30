"""비밀값 가리기 — 로그 · DB 오류 기록 · 운영 DM 에 키가 새지 않게.

법제처(`OC=`) · 국회(`KEY=`) · Gemini(`key=`) 는 키를 **URL 쿼리**로 받고, 텔레그램은 URL 경로
(`/bot<토큰>/`)에 넣는다. httpx 는 INFO 로그와 `HTTPStatusError` 메시지에 그 URL 을 그대로 싣는다
(2026-10-12 수집 로그에서 확인). 그래서 설정된 비밀값 자체와 URL 속 자리를 함께 가린다.
"""

from __future__ import annotations

import logging
import re

from app.config import Settings, get_settings

MASK = "***"

# 키 이름은 서비스마다 대소문자가 다르다 (OC · KEY · key · serviceKey)
# 앞이 글자 · 숫자가 아니어야 한다 — access_token 의 token 처럼 '_' 뒤도 잡고, monkey= 같은 말은
# 안 잡게
_QUERY_SECRET = re.compile(
    r"(?i)(?<![a-z0-9])(OC|KEY|serviceKey|api_key|apikey|token|access_token|input_token"
    r"|client_secret|refresh_token|fb_exchange_token)=([^&\s\"'#]+)"
)
# 헤더 · 예외 메시지에 실린 Bearer 토큰
_BEARER = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]{8,}")
_TELEGRAM_TOKEN = re.compile(r"\bbot\d+:[A-Za-z0-9_-]+")

_SECRET_FIELDS = (
    "law_api_oc",
    "assembly_api_key",
    "anthropic_api_key",
    "gemini_api_key",
    "groq_api_key",
    "openrouter_api_key",
    "local_llm_api_key",
    "telegram_bot_token",
    "telegram_webhook_secret",
    "revalidate_secret",
    "jwt_secret",
    "openai_api_key",
    "kakao_rest_key",
    "kakao_client_secret",
    "google_client_secret",
    "threads_app_secret",
    "instagram_app_secret",
)


def _secrets(settings: Settings) -> list[str]:
    values = [getattr(settings, name, None) for name in _SECRET_FIELDS]
    # 너무 짧은 값은 일반 단어를 지울 수 있다 — 4자 이상만 통째로 가린다
    return sorted({v for v in values if isinstance(v, str) and len(v) >= 4}, key=len, reverse=True)


def redact(text: object, settings: Settings | None = None) -> str:
    out = str(text)
    for secret in _secrets(settings or get_settings()):
        out = out.replace(secret, MASK)
    out = _QUERY_SECRET.sub(lambda m: f"{m.group(1)}={MASK}", out)
    out = _BEARER.sub(f"Bearer {MASK}", out)
    return _TELEGRAM_TOKEN.sub(f"bot{MASK}", out)


class RedactFilter(logging.Filter):
    """핸들러에 붙여 모든 로그 레코드의 메시지를 가린다."""

    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        cleaned = redact(message)
        if cleaned != message:
            record.msg, record.args = cleaned, None
        if record.exc_info and not record.exc_text:
            # 포매터는 exc_text 가 있으면 그것을 쓴다 — 트레이스백 속 URL 도 가린다
            record.exc_text = redact(logging.Formatter().formatException(record.exc_info))
        return True


def install_log_redaction() -> None:
    """루트 · uvicorn 핸들러 전부에 필터를 단다. 로깅 설정이 끝난 뒤에 부른다."""
    root = logging.getLogger()
    if not root.handlers:
        # uvicorn 은 루트에 핸들러를 달지 않는다 — 앱 로그가 필터 없는 lastResort 로 가지 않게
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
        root.addHandler(handler)
    loggers = [logging.getLogger(name) for name in ("", "uvicorn", "uvicorn.error")]
    for handler in [h for logger in loggers for h in logger.handlers]:
        if not any(isinstance(f, RedactFilter) for f in handler.filters):
            handler.addFilter(RedactFilter())
    # 요청 URL 마다 한 줄씩 찍는 INFO 는 운영 로그에 쓸모가 적다
    logging.getLogger("httpx").setLevel(logging.WARNING)
