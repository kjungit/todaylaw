"""최소 레이트리밋 — 프로세스 메모리, 60초 슬라이딩 창.

다중 워커·인스턴스에서는 근사치일 뿐이다. 정확한 제한이 필요해지면 Redis 로
옮긴다 (Celery 브로커로 Redis 를 들이면 함께 쓰면 된다).
키는 호출부가 용도 접두사를 붙여 충돌을 피한다 (예: "react:{user_id}", "view:{ip}").
"""

from __future__ import annotations

import time
from collections import defaultdict

from fastapi import HTTPException

_hits: dict[str, list[float]] = defaultdict(list)


def check_rate_limit(key: str, limit: int) -> None:
    """분당 limit 회를 넘으면 429."""
    now = time.monotonic()
    window = _hits[key]
    window[:] = [t for t in window if now - t < 60]
    if len(_hits) > 10_000:
        # 키(사용자·IP)가 끝없이 늘어 메모리가 새지 않게 — 창이 빈 키를 정리한다
        for stale in [k for k, v in _hits.items() if not v or now - v[-1] >= 60]:
            _hits.pop(stale, None)
        window = _hits[key]
    if len(window) >= limit:
        raise HTTPException(429, "요청이 너무 잦습니다. 잠시 후 다시 시도해 주세요.")
    window.append(now)
