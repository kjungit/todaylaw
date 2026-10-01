"""배치 완료 후 화면 캐시 무효화 호출."""

from __future__ import annotations

import httpx

from app.config import Settings
from app.notify.revalidate import trigger_revalidate


def _client(status: int, seen: list[httpx.Request]) -> httpx.AsyncClient:
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(status, json={})

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


async def test_skipped_without_secret():
    seen: list[httpx.Request] = []
    assert await trigger_revalidate(Settings(revalidate_secret=None), _client(200, seen)) is False
    assert seen == []


async def test_posts_secret_header_to_site():
    seen: list[httpx.Request] = []
    settings = Settings(revalidate_secret="x", SITE_URL="https://todaylaw.kr/")
    assert await trigger_revalidate(settings, _client(200, seen)) is True
    assert str(seen[0].url) == "https://todaylaw.kr/api/revalidate"
    assert seen[0].headers["x-revalidate-secret"] == "x"


async def test_failure_does_not_raise():
    seen: list[httpx.Request] = []
    assert await trigger_revalidate(Settings(revalidate_secret="x"), _client(401, seen)) is False


def test_empty_env_values_mean_unset(monkeypatch):
    """`.env.example` 을 그대로 복사한 빈 값 때문에 기동이 깨지면 안 된다."""
    monkeypatch.setenv("TELEGRAM_ADMIN_CHAT_ID", "")
    monkeypatch.setenv("REVALIDATE_SECRET", "")
    settings = Settings()
    assert settings.telegram_admin_chat_id is None
    assert settings.revalidate_secret is None
