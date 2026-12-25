"""SNS 자동 게시 — 스레드(Threads) · 인스타그램 (.docs/12_텔레그램_SNS운영.md).

둘 다 Meta Graph API 라 흐름이 같다: 컨테이너 생성 → 처리 완료 대기 → 게시.
여러 장은 장마다 컨테이너를 만들고 그 id 들을 묶는 컨테이너(CAROUSEL)를 하나 더 만들어 게시한다.
인스타는 첫 장 비율로 나머지를 자르므로 같은 크기의 그림끼리만 묶는다.
이미지는 URL 로 넘기고 Meta 가 직접 가져간다(텔레그램 sendPhoto 와 같은 방식).
인스타그램은 JPEG 만 받으므로 캡처 URL 에 format=jpg 를 붙인다.

채널은 social_tokens 행이 있으면 켜진 것이다 (발급: `python -m app.tools.social_auth`).
스레드 장기 토큰은 60일짜리라 만료 20일 전부터 배치가 갱신해 DB 에 다시 쓴다.

인스타는 Unified login(비즈니스용 Facebook 로그인 + 구성 ID)으로 붙인다 — 2026년 10월 말부터
새 Meta 앱엔 "Instagram 로그인"(graph.instagram.com)이 안 나온다. 받는 토큰은 만료가 없는
시스템 사용자 토큰이라 갱신하지 않고, API 는 graph.facebook.com, 계정은
/me/assigned_instagram_accounts 로 찾는다. 게시 엣지(media · media_publish)는 같다.

X(구 트위터)는 2026년부터 게시가 건당 유료(링크 포함 글은 더 비쌈)라 넣지 않았고,
틱톡은 앱 심사 전엔 비공개 게시만 되므로 제외했다.
게시 실패는 본 서비스에 영향이 없어야 한다 — 예외 대신 로그와 None.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import SocialToken

log = logging.getLogger(__name__)

TOKEN_LIFETIME = timedelta(days=60)
REFRESH_BEFORE = timedelta(days=20)  # 만료가 이보다 가까우면 갱신
THREADS_TEXT_LIMIT = 500
INSTAGRAM_CAPTION_LIMIT = 2200


@dataclass(frozen=True, slots=True)
class ProviderSpec:
    name: str
    base: str  # 그래프 API 루트 (버전 포함)
    create_edge: str  # 컨테이너 생성 엣지
    publish_edge: str  # 게시 엣지
    status_field: str  # 컨테이너 상태 필드 이름
    text_field: str  # 본문 파라미터 이름
    refresh_url: str | None  # None 이면 만료 없는 토큰 — 갱신하지 않는다
    refresh_grant: str | None
    text_posts: bool  # 이미지 없는 글을 올릴 수 있나 (인스타는 불가)
    text_limit: int
    image_format: str | None  # 캡처 URL 에 붙일 format= (None 이면 PNG 그대로)
    # /me 로 토큰 주인을 확인할 때 요청할 필드.
    # 스레드에는 user_id 가 없어서 요청하면 통째로 거부된다
    me_fields: str = "id,username"
    # 토큰 주인 계정을 찾는 경로. 목록 응답({"data": [...]})이면 첫 항목의 id 를 쓴다
    me_path: str = "me"
    create_extra: dict[str, str] = field(default_factory=dict)


SPECS: dict[str, ProviderSpec] = {
    "threads": ProviderSpec(
        name="threads",
        base="https://graph.threads.net/v1.0",
        create_edge="threads",
        publish_edge="threads_publish",
        status_field="status",
        text_field="text",
        refresh_url="https://graph.threads.net/refresh_access_token",
        refresh_grant="th_refresh_token",
        text_posts=True,
        text_limit=THREADS_TEXT_LIMIT,
        image_format=None,
    ),
    "instagram": ProviderSpec(
        name="instagram",
        base="https://graph.facebook.com/v23.0",
        create_edge="media",
        publish_edge="media_publish",
        status_field="status_code",
        text_field="caption",
        refresh_url=None,
        refresh_grant=None,
        text_posts=False,
        text_limit=INSTAGRAM_CAPTION_LIMIT,
        image_format="jpg",
        me_path="me/assigned_instagram_accounts",
    ),
}

LABELS = {"threads": "스레드", "instagram": "인스타"}


class SocialPoster(Protocol):
    name: str
    text_posts: bool
    image_format: str | None

    async def post_image(self, image_url: str, text: str) -> str | None: ...

    async def post_album(self, image_urls: list[str], text: str) -> str | None: ...

    async def post_text(self, text: str, link: str | None = None) -> str | None: ...


@dataclass
class StubSocial:
    """키 없이 쓰는 기록용 구현 (테스트)."""

    name: str = "threads"
    text_posts: bool = True
    image_format: str | None = None
    fail: bool = False
    sent: list[dict[str, Any]] = field(default_factory=list)

    async def post_image(self, image_url, text):
        if self.fail:
            return None
        self.sent.append({"kind": "image", "image_url": image_url, "text": text})
        return f"{self.name}-{len(self.sent)}"

    async def post_album(self, image_urls, text):
        if self.fail:
            return None
        self.sent.append({"kind": "album", "image_urls": image_urls, "text": text})
        return f"{self.name}-{len(self.sent)}"

    async def post_text(self, text, link=None):
        if self.fail or not self.text_posts:
            return None
        self.sent.append({"kind": "text", "text": text, "link": link})
        return f"{self.name}-{len(self.sent)}"


def http_client_factory() -> httpx.AsyncClient:
    """테스트에서 MockTransport 로 바꾼다."""
    return httpx.AsyncClient(timeout=httpx.Timeout(20.0))


def clip(text: str, limit: int) -> str:
    """글자 수 상한에 맞춰 자른다. 링크가 마지막 줄이라 앞쪽 본문을 줄인다."""
    if len(text) <= limit:
        return text
    head, _, tail = text.rpartition("\n")
    room = limit - len(tail) - 2  # "…\n"
    return (head[:room].rstrip() + "…\n" + tail) if room > 0 else text[:limit]


class MetaPoster:
    """Threads / Instagram Graph API 게시기. 컨테이너 생성 → 완료 대기 → 게시."""

    poll_interval = 3.0
    poll_max = 20  # 최대 1분

    def __init__(self, spec: ProviderSpec, user_id: str, token: str) -> None:
        self.spec = spec
        self.name = spec.name
        self.text_posts = spec.text_posts
        self.image_format = spec.image_format
        self.user_id = user_id
        self.token = token

    async def _call(self, method: str, url: str, **params: Any) -> dict | None:
        params["access_token"] = self.token
        try:
            async with http_client_factory() as client:
                if method == "GET":
                    response = await client.get(url, params=params)
                else:
                    response = await client.post(url, data=params)
            body = response.json()
            if response.status_code >= 400 or "error" in body:
                message = (body.get("error") or {}).get("message") or body
                log.warning("%s %s 실패: %s", self.name, url.rsplit("/", 1)[-1], message)
                return None
            return body
        except Exception as exc:  # noqa: BLE001 — 게시 실패가 서비스로 번지지 않게
            log.warning("%s 예외: %s", self.name, exc)
            return None

    async def _wait(self, container_id: str) -> bool:
        for _ in range(self.poll_max):
            body = await self._call(
                "GET", f"{self.spec.base}/{container_id}", fields=self.spec.status_field
            )
            if body is None:
                return False
            status = body.get(self.spec.status_field)
            if status in ("FINISHED", "PUBLISHED"):
                return True
            if status in ("ERROR", "EXPIRED"):
                log.warning("%s 컨테이너 %s: %s", self.name, container_id, status)
                return False
            await asyncio.sleep(self.poll_interval)
        log.warning("%s 컨테이너 %s 처리 대기 초과", self.name, container_id)
        return False

    async def _container(self, params: dict[str, Any]) -> str | None:
        """컨테이너를 만들고 처리가 끝날 때까지 기다린다 → 컨테이너 id."""
        created = await self._call(
            "POST", f"{self.spec.base}/{self.user_id}/{self.spec.create_edge}", **params
        )
        if not created or not created.get("id"):
            return None
        container_id = str(created["id"])
        return container_id if await self._wait(container_id) else None

    async def _publish(self, params: dict[str, Any]) -> str | None:
        container_id = await self._container(params)
        if container_id is None:
            return None
        published = await self._call(
            "POST",
            f"{self.spec.base}/{self.user_id}/{self.spec.publish_edge}",
            creation_id=container_id,
        )
        post_id = published.get("id") if published else None
        if post_id:
            log.info("%s 게시 완료: %s", self.name, post_id)
        return str(post_id) if post_id else None

    async def post_image(self, image_url: str, text: str) -> str | None:
        params = {
            "image_url": image_url,
            self.spec.text_field: clip(text, self.spec.text_limit),
            **self.spec.create_extra,
        }
        if self.name == "threads":
            params["media_type"] = "IMAGE"
        return await self._publish(params)

    async def post_album(self, image_urls: list[str], text: str) -> str | None:
        """여러 장을 한 게시물로 (2~20장, 게시 1건으로 센다). 한 장이라도 실패하면 안 올린다."""
        children: list[str] = []
        for url in image_urls:
            params = {"image_url": url, "is_carousel_item": "true", **self.spec.create_extra}
            if self.name == "threads":
                params["media_type"] = "IMAGE"
            child = await self._container(params)
            if child is None:
                return None
            children.append(child)
        return await self._publish(
            {
                "media_type": "CAROUSEL",
                "children": ",".join(children),
                self.spec.text_field: clip(text, self.spec.text_limit),
                **self.spec.create_extra,
            }
        )

    async def post_text(self, text: str, link: str | None = None) -> str | None:
        if not self.text_posts:
            return None
        params = {"media_type": "TEXT", self.spec.text_field: clip(text, self.spec.text_limit)}
        if link:
            params["link_attachment"] = link
        return await self._publish(params)

    async def whoami(self) -> str | None:
        """토큰 주인의 계정 ID. 스레드는 /me 의 id, 인스타는 구성에서 고른 인스타 계정의 id."""
        body = await self._call(
            "GET", f"{self.spec.base}/{self.spec.me_path}", fields=self.spec.me_fields
        )
        if not body:
            return None
        if "data" in body:
            accounts = [a for a in body["data"] if a.get("id")]
            if not accounts:
                log.warning("%s: 연결된 계정 없음 — 로그인 때 인스타 계정을 골랐나", self.name)
                return None
            return str(accounts[0]["id"])
        return str(body["id"]) if body.get("id") else None

    async def refresh(self) -> tuple[str, datetime] | None:
        """장기 토큰 갱신 → (새 토큰, 만료 시각). 발급 24시간 안에는 Meta 가 거부한다."""
        if self.spec.refresh_url is None:
            return None
        body = await self._call(
            "GET", self.spec.refresh_url, grant_type=self.spec.refresh_grant
        )
        if not body or not body.get("access_token"):
            return None
        seconds = int(body.get("expires_in") or TOKEN_LIFETIME.total_seconds())
        return str(body["access_token"]), datetime.now(UTC) + timedelta(seconds=seconds)


# --- 토큰 저장소 ----------------------------------------------------------------

async def load_posters(session: AsyncSession) -> list[MetaPoster]:
    """social_tokens 에 행이 있는 채널만. 순서는 SPECS 순(스레드 → 인스타)."""
    rows = {
        row.provider: row
        for row in (await session.execute(select(SocialToken))).scalars()
        if row.provider in SPECS
    }
    return [
        MetaPoster(SPECS[name], rows[name].user_id, rows[name].access_token)
        for name in SPECS
        if name in rows
    ]


async def save_token(
    session: AsyncSession,
    provider: str,
    user_id: str,
    access_token: str,
    expires_at: datetime | None,
) -> None:
    row = await session.get(SocialToken, provider)
    if row is None:
        session.add(
            SocialToken(
                provider=provider,
                user_id=user_id,
                access_token=access_token,
                expires_at=expires_at,
            )
        )
    else:
        row.user_id = user_id
        row.access_token = access_token
        row.expires_at = expires_at
    await session.commit()


async def refresh_expiring_tokens(session: AsyncSession, now: datetime | None = None) -> list[str]:
    """만료 20일 전부터 갱신. 돌려주는 값은 사람이 읽는 메모(채널별 결과)."""
    now = now or datetime.now(UTC)
    notes: list[str] = []
    for row in (await session.execute(select(SocialToken))).scalars():
        if row.provider not in SPECS or SPECS[row.provider].refresh_url is None:
            continue
        if row.expires_at is not None and row.expires_at - now > REFRESH_BEFORE:
            continue
        poster = MetaPoster(SPECS[row.provider], row.user_id, row.access_token)
        refreshed = await poster.refresh()
        label = LABELS.get(row.provider, row.provider)
        if refreshed is None:
            left = f"{(row.expires_at - now).days}일" if row.expires_at else "알 수 없음"
            notes.append(f"{label} 토큰 갱신 실패 (남은 기간 {left}) → social_auth 로 다시 발급")
            continue
        row.access_token, row.expires_at = refreshed
        notes.append(f"{label} 토큰 갱신 → {row.expires_at:%Y-%m-%d} 까지")
    await session.commit()
    return notes
