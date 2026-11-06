"""자주 보는 목록 응답의 인스턴스 메모리 캐시.

데이터는 하루 한 번(06:00 배치)만 바뀌므로, 조회가 몰리는 목록 엔드포인트의
앞쪽 페이지만 짧게(기본 60초) 들고 있어도 반복 조회 부하 대부분을 흡수한다.

- 대상: CACHED_PATHS 의 GET 200 응답만. 검색(검색어)·상세(항목 id)는 키 종류가
  무한해 적중률이 낮으므로 캐시하지 않는다.
- `offset` 이 MAX_OFFSET 을 넘는 깊은 페이지도 캐시하지 않는다. 크롤러가 뒷페이지를
  훑어도 자주 보는 앞페이지가 캐시에서 밀려나지 않게 하기 위함이다.
- 인스턴스별 캐시라 배치 직후 최대 TTL 만큼 이전 데이터가 보일 수 있다.
  TTL 을 60초로 짧게 두는 이유다 (적중률은 트래픽이 몰릴 때만 중요하다).
"""

from __future__ import annotations

import time
from collections import OrderedDict
from collections.abc import Callable

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

# 목록(카테고리) 엔드포인트만. 경로는 정확히 일치해야 한다 (/api/laws/{id} 같은 상세 제외).
CACHED_PATHS = frozenset(
    {
        "/api/laws/day",
        "/api/laws/shortcuts",
        "/api/laws/effective",
        "/api/laws/effective/today",
        "/api/laws/effective/grouped",
        "/api/laws/departments",
        "/api/laws/departments/summary",
        "/api/bills",
        "/api/bills/today",
        "/api/bills/grouped",
        "/api/bills/counts",
        "/api/bills/latest",
        "/api/calendar",
        "/api/calendar/next-effective",
        "/api/calendar/upcoming",
        "/api/popular",
    }
)

# 웹의 페이지 크기(최대 50)로 3페이지쯤. 그보다 깊으면 통과시킨다.
MAX_OFFSET = 150

MAX_ENTRIES = 512


class TTLCache:
    """만료 시간 + LRU 상한이 있는 단순 dict. 이벤트 루프 하나에서만 쓴다."""

    def __init__(
        self,
        ttl: float,
        max_entries: int = MAX_ENTRIES,
        now: Callable[[], float] = time.monotonic,
    ) -> None:
        self.ttl = ttl
        self.max_entries = max_entries
        self._now = now
        self._data: OrderedDict[str, tuple[float, object]] = OrderedDict()

    def get(self, key: str) -> object | None:
        entry = self._data.get(key)
        if entry is None:
            return None
        expires, value = entry
        if self._now() >= expires:
            del self._data[key]
            return None
        self._data.move_to_end(key)
        return value

    def set(self, key: str, value: object) -> None:
        self._data[key] = (self._now() + self.ttl, value)
        self._data.move_to_end(key)
        while len(self._data) > self.max_entries:
            self._data.popitem(last=False)

    def clear(self) -> None:
        self._data.clear()


class PageCacheMiddleware(BaseHTTPMiddleware):
    """CACHED_PATHS 의 GET 200 응답 본문을 TTL 동안 재사용한다."""

    def __init__(self, app, ttl: float, max_entries: int = MAX_ENTRIES) -> None:
        super().__init__(app)
        self.ttl = ttl
        self.cache = TTLCache(ttl, max_entries)

    def _key(self, request: Request) -> str | None:
        """캐시 대상이면 키, 아니면 None."""
        if request.method != "GET" or request.url.path not in CACHED_PATHS:
            return None
        offset = request.query_params.get("offset", "0")
        if not offset.isdigit() or int(offset) > MAX_OFFSET:
            return None
        return f"{request.url.path}?{sorted(request.query_params.multi_items())}"

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        key = self._key(request)
        if key is None:
            return await call_next(request)

        cached = self.cache.get(key)
        if cached is not None:
            body, media_type = cached
            return self._response(body, media_type, "hit")

        response = await call_next(request)
        if response.status_code != 200:
            return response

        body = b"".join([chunk async for chunk in response.body_iterator])
        media_type = response.headers.get("content-type", "application/json")
        self.cache.set(key, (body, media_type))
        return self._response(body, media_type, "miss")

    def _response(self, body: bytes, media_type: str, state: str) -> Response:
        return Response(
            body,
            status_code=200,
            media_type=media_type,
            # 직접 호출하는 클라이언트(브라우저·웹 서버)도 같은 시간만큼 들고 있게 한다.
            headers={"Cache-Control": f"public, max-age={int(self.ttl)}", "X-Cache": state},
        )
