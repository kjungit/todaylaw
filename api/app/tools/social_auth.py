"""SNS 게시 토큰 발급·저장 (.docs/12_텔레그램_SNS운영.md).

    uv run python -m app.tools.social_auth threads --login          # 브라우저 인증 → 장기 토큰 저장
    uv run python -m app.tools.social_auth instagram --login
    uv run python -m app.tools.social_auth threads --token-file ~/todaylaw-prod/threads-token.txt
    uv run python -m app.tools.social_auth threads --status
    uv run python -m app.tools.social_auth threads --remove        # 그 채널 게시 끄기

--login 흐름: 인증 주소를 찍어 주면 브라우저에서 열어 허용 → 리디렉션된 주소(code 포함)를
그대로 붙여넣는다 → 토큰으로 바꿔 DB 에 저장한다.
  스레드: 1시간짜리 토큰 → 60일짜리 장기 토큰. 이후 갱신은 매일 아침 배치(telegram_digest)가 한다.
  인스타: Unified login(facebook.com/dialog/oauth + 구성 ID) → 만료 없는 시스템 사용자 토큰.
          INSTAGRAM_APP_ID/SECRET 은 Meta 앱(앱 설정 > 기본 설정)의 앱 ID·시크릿,
          INSTAGRAM_LOGIN_CONFIG_ID 는 Instagram API > API setup with Unified login 의 구성 ID.

--token-file: 대시보드의 토큰 생성기로 받은 장기 토큰을 파일로 저장했을 때.
토큰은 터미널에 직접 치지 말고 파일로 넘긴다(쉘 히스토리에 남지 않게).
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlparse

import httpx

from app.config import get_settings
from app.db import SessionLocal
from app.models import SocialToken
from app.notify.social import SPECS, TOKEN_LIFETIME, MetaPoster, save_token

AUTH = {
    "threads": {
        "authorize": "https://threads.net/oauth/authorize",
        "token": "https://graph.threads.net/oauth/access_token",
        "long_lived": "https://graph.threads.net/access_token",
        "exchange_grant": "th_exchange_token",
        "scope": "threads_basic,threads_content_publish",
    },
    # Unified login — 권한(scope)은 구성에 들어 있어서 config_id 로 대신한다
    "instagram": {
        "authorize": "https://www.facebook.com/v23.0/dialog/oauth",
        "token": "https://graph.facebook.com/v23.0/oauth/access_token",
    },
}


def authorize_url(provider: str, app_id: str, redirect: str, config_id: str | None = None) -> str:
    params = {"client_id": app_id, "redirect_uri": redirect, "response_type": "code"}
    if provider == "instagram":
        # 대시보드가 이 구성으로 만들어 주는 로그인 URL 과 같은 값
        params |= {"config_id": config_id or "", "override_default_response_type": "true"}
    else:
        params["scope"] = AUTH[provider]["scope"]
    return f"{AUTH[provider]['authorize']}?{urlencode(params)}"


def code_from_redirect(pasted: str) -> str | None:
    """리디렉션된 주소(또는 code 값 자체)에서 code 를 꺼낸다. 인스타는 끝에 `#_` 가 붙는다."""
    pasted = pasted.strip()
    if not pasted:
        return None
    if "://" not in pasted:
        return pasted.removesuffix("#_") or None
    query = parse_qs(urlparse(pasted).query)
    code = (query.get("code") or [None])[0]
    return code.removesuffix("#_") if code else None


async def exchange_code(provider: str, app_id: str, secret: str, redirect: str, code: str) -> str:
    """code → 단기 토큰 → 장기 토큰(인스타는 바로 만료 없는 토큰). 실패하면 메시지와 함께 예외."""
    auth = AUTH[provider]
    async with httpx.AsyncClient(timeout=30.0) as client:
        if provider == "instagram":
            response = await client.get(
                auth["token"],
                params={
                    "client_id": app_id,
                    "client_secret": secret,
                    "redirect_uri": redirect,
                    "code": code,
                },
            )
            body = response.json()
            if "access_token" not in body:
                raise SystemExit(f"토큰 실패: {(body.get('error') or {}).get('message') or body}")
            return body["access_token"]
        short = await client.post(
            auth["token"],
            data={
                "client_id": app_id,
                "client_secret": secret,
                "grant_type": "authorization_code",
                "redirect_uri": redirect,
                "code": code,
            },
        )
        body = short.json()
        if "access_token" not in body:
            raise SystemExit(f"단기 토큰 실패: {body}")
        long = await client.get(
            auth["long_lived"],
            params={
                "grant_type": auth["exchange_grant"],
                "client_secret": secret,
                "access_token": body["access_token"],
            },
        )
        body = long.json()
        if "access_token" not in body:
            raise SystemExit(f"장기 토큰 실패: {body}")
        return body["access_token"]


async def store(provider: str, token: str) -> None:
    poster = MetaPoster(SPECS[provider], "me", token)
    user_id = await poster.whoami()
    if not user_id:
        raise SystemExit("토큰으로 계정을 확인하지 못했습니다 — 토큰이나 권한(scope)을 확인하세요.")
    if SPECS[provider].refresh_url is None:
        expires, note = None, "만료 없음 (시스템 사용자 토큰)"
    else:
        expires = datetime.now(UTC) + TOKEN_LIFETIME
        note = f"만료 {expires:%Y-%m-%d} (배치가 자동 갱신)"
    async with SessionLocal() as session:
        await save_token(session, provider, user_id, token, expires)
    print(f"{provider} 저장 완료 · 계정 {user_id} · {note}")


async def status(provider: str) -> None:
    async with SessionLocal() as session:
        row = await session.get(SocialToken, provider)
    if row is None:
        print(f"{provider}: 토큰 없음 (게시 꺼짐)")
        return
    if row.expires_at:
        left = (row.expires_at - datetime.now(UTC)).days
        expiry = f"만료 {row.expires_at:%Y-%m-%d} (남은 {left}일)"
    elif SPECS[provider].refresh_url is None:
        expiry = "만료 없음"
    else:
        expiry = "만료 알 수 없음"
    print(f"{provider}: 계정 {row.user_id} · 토큰 {len(row.access_token)}자 · {expiry}")


async def remove(provider: str) -> None:
    async with SessionLocal() as session:
        row = await session.get(SocialToken, provider)
        if row is None:
            print(f"{provider}: 이미 없음")
            return
        await session.delete(row)
        await session.commit()
    print(f"{provider}: 삭제 — 이 채널엔 더 올리지 않습니다")


async def login(provider: str) -> None:
    settings = get_settings()
    app_id = getattr(settings, f"{provider}_app_id")
    secret = getattr(settings, f"{provider}_app_secret")
    if not app_id or not secret:
        name = provider.upper()
        raise SystemExit(f"{name}_APP_ID / {name}_APP_SECRET 를 .env 에 넣으세요.")
    config_id = settings.instagram_login_config_id if provider == "instagram" else None
    if provider == "instagram" and not config_id:
        raise SystemExit("INSTAGRAM_LOGIN_CONFIG_ID(Unified login 구성 ID)를 .env 에 넣으세요.")
    redirect = settings.social_oauth_redirect
    print("1) 아래 주소를 브라우저에서 열고 허용을 누르세요:\n")
    print(authorize_url(provider, app_id, redirect, config_id))
    print(f"\n2) 허용 뒤 이동한 주소({redirect}?code=... )를 통째로 복사해 여기 붙여넣고 Enter:")
    code = code_from_redirect(sys.stdin.readline())
    if not code:
        raise SystemExit("code 를 찾지 못했습니다. 이동한 주소 전체를 붙여넣어 주세요.")
    token = await exchange_code(provider, app_id, secret, redirect, code)
    await store(provider, token)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SNS 게시 토큰 발급·저장")
    parser.add_argument("provider", choices=sorted(SPECS))
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--login", action="store_true", help="브라우저 OAuth 로 발급")
    group.add_argument("--token-file", type=Path, help="장기 토큰이 든 파일")
    group.add_argument("--status", action="store_true")
    group.add_argument("--remove", action="store_true")
    args = parser.parse_args(argv)
    # 그래프 API 가 돌려준 실패 사유(log.warning)를 터미널에 보이게
    logging.basicConfig(level=logging.WARNING, format="%(message)s")

    if args.login:
        asyncio.run(login(args.provider))
    elif args.token_file:
        token = args.token_file.read_text().strip()
        if not token:
            raise SystemExit("토큰 파일이 비어 있습니다.")
        asyncio.run(store(args.provider, token))
    elif args.status:
        asyncio.run(status(args.provider))
    else:
        asyncio.run(remove(args.provider))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
