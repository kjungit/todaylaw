"""배치 완료 → Next.js On-Demand Revalidation 호출 (docs/09 5절).

실패해도 배치는 성공으로 둔다 — 최악의 경우 ISR 1시간 뒤에 반영될 뿐이다.
"""

from __future__ import annotations

import logging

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
