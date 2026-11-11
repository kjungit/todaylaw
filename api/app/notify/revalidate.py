"""배치 완료 → Next.js On-Demand Revalidation 호출 (.docs/09 5절).

실패해도 배치는 성공으로 둔다 — 최악의 경우 ISR 1시간 뒤에 반영될 뿐이다.
무효화 뒤에는 많이 보는 화면을 한 번씩 불러 캐시를 다시 채운다(warm_pages).
"""

from __future__ import annotations

import logging
from datetime import date

import httpx

from app.config import Settings

log = logging.getLogger(__name__)


async def trigger_revalidate(
    settings: Settings, client: httpx.AsyncClient | None = None
) -> bool:
    if not settings.revalidate_secret:
        return False  # 설정 안 됨 → 조용히 건너뛴다
    url = f"{settings.site_url.rstrip('/')}/api/revalidate"
    owned = client is None
    client = client or httpx.AsyncClient(timeout=httpx.Timeout(10.0))
    try:
        response = await client.post(
            url, headers={"x-revalidate-secret": settings.revalidate_secret}
        )
        if response.status_code != 200:
            log.warning("revalidate 실패 %s: %s", response.status_code, response.text[:200])
            return False
        return True
    except Exception as exc:  # noqa: BLE001
        log.warning("revalidate 예외: %s", exc)
        return False
    finally:
        if owned:
            await client.aclose()


def warm_paths(today: date) -> list[str]:
    """캐시를 지운 직후 첫 사용자들이 몰리는 화면. 상세는 수가 많아 넣지 않는다."""
    return [
        "/",
        "/?tab=bill",
        f"/date/{today.isoformat()}",
        "/calendar",
        "/bills?period=month",
        "/dept",
    ]


async def warm_pages(
    settings: Settings, today: date, client: httpx.AsyncClient | None = None
) -> int:
    """화면을 차례로 한 번씩 불러 ISR 캐시를 채운다. 성공한 화면 수.

    캐시가 빈 채로 사용자가 몰리면 요청이 전부 API · DB 로 가서 수 초씩 느려진다
    (부하 테스트: 사용자 500명에서 p95 4~5초). 동시에 부르면 그 부하를 배치가 직접 만드므로
    하나씩 부른다. 실패해도 배치는 성공으로 둔다.
    """
    base = settings.site_url.rstrip("/")
    owned = client is None
    client = client or httpx.AsyncClient(timeout=httpx.Timeout(30.0))
    warmed = 0
    try:
        for path in warm_paths(today):
            try:
                response = await client.get(f"{base}{path}")
            except Exception as exc:  # noqa: BLE001
                log.warning("warm 예외 %s: %s", path, exc)
                continue
            if response.status_code == 200:
                warmed += 1
            else:
                log.warning("warm 실패 %s: %s", path, response.status_code)
        return warmed
    finally:
        if owned:
            await client.aclose()
