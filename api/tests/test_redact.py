"""비밀값 가리기 — 키가 URL 에 실려 로그 · DB · DM 으로 새던 경로."""

from __future__ import annotations

import logging

import httpx

from app.config import Settings
from app.redact import MASK, RedactFilter, redact

SETTINGS = Settings(law_api_oc="lawkey123", assembly_api_key="asm-key-456")


def test_configured_secrets_and_url_slots_are_masked():
    text = (
        "GET http://www.law.go.kr/DRF/lawService.do?OC=lawkey123&target=law&MST=1 "
        "https://open.assembly.go.kr/x?KEY=asm-key-456&Type=json "
        "https://generativelanguage.googleapis.com/v1/m?key=AIzaUnconfigured "
        "https://api.telegram.org/bot123456:ABC-def_ghi/sendMessage"
    )
    out = redact(text, SETTINGS)
    for secret in ("lawkey123", "asm-key-456", "AIzaUnconfigured", "ABC-def_ghi"):
        assert secret not in out
    assert f"OC={MASK}&target=law" in out and f"bot{MASK}/sendMessage" in out


def test_meta_oauth_and_bearer_tokens_are_masked():
    text = (
        "GET https://graph.threads.net/v1.0/me?fields=id&access_token=THAAsecret123456 "
        "https://graph.facebook.com/v23.0/oauth/access_token"
        "?client_id=1&client_secret=s3cr3tvalue&code=x "
        "debug_token?input_token=IGAAtok999 Authorization: Bearer sk-proj-abcdef123456"
    )
    out = redact(text, SETTINGS)
    for secret in ("THAAsecret123456", "s3cr3tvalue", "IGAAtok999", "sk-proj-abcdef123456"):
        assert secret not in out
    assert "fields=id" in out and "client_id=1" in out  # 비밀이 아닌 값은 그대로
    assert redact("monkey=banana", SETTINGS) == "monkey=banana"


def test_configured_app_secrets_are_masked():
    settings = Settings(openai_api_key="sk-live-openai-xyz", threads_app_secret="th-app-secret-1")
    out = redact("key sk-live-openai-xyz and th-app-secret-1", settings)
    assert "sk-live-openai-xyz" not in out and "th-app-secret-1" not in out


def test_http_status_error_message_is_masked():
    request = httpx.Request("GET", "http://www.law.go.kr/DRF/lawSearch.do?OC=lawkey123&page=2")
    response = httpx.Response(500, request=request)
    error = httpx.HTTPStatusError("boom", request=request, response=response)
    try:
        response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        error = exc
    assert "lawkey123" in str(error)  # httpx 는 URL 을 그대로 싣는다 — 그래서 가린다
    assert "lawkey123" not in redact(error, SETTINGS)


def test_log_filter_masks_message_args_and_traceback(monkeypatch):
    monkeypatch.setattr("app.redact.get_settings", lambda: SETTINGS)
    try:
        raise RuntimeError("http://x?OC=lawkey123")
    except RuntimeError:
        import sys

        record = logging.LogRecord(
            "t", logging.WARNING, __file__, 1, "실패 %s", ("?KEY=asm-key-456",), sys.exc_info()
        )
    assert RedactFilter().filter(record)
    assert record.getMessage() == f"실패 ?KEY={MASK}"
    assert "lawkey123" not in record.exc_text
