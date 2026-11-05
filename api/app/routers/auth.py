"""소셜 로그인 — 카카오.

흐름 (웹과 API 가 다른 도메인이라 코드 교환은 API 가 맡는다):
  1. 웹이 GET /api/auth/kakao/login-url 로 인가 주소를 받아 카카오로 보낸다.
     (REST 키를 웹 번들에 넣지 않기 위해 API 가 조립한다)
  2. 카카오가 웹의 redirect_uri(/login/kakao)로 code 를 돌려준다.
  3. 웹이 POST /api/auth/kakao 로 code 를 보내면, API 가 카카오와 교환해
     (client_secret 은 서버에만 있다) 사용자를 upsert 하고 JWT 를 발급한다.

redirect_uri 는 카카오 콘솔의 [카카오 로그인 → Redirect URI] 에 등록된 값만
동작한다 — 등록 안 된 주소는 카카오가 거부하므로 여기서 따로 막지 않는다.
"""

from __future__ import annotations

from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.auth import CurrentUser, issue_token, upsert_user
from app.config import get_settings
from app.db import SessionDep

router = APIRouter(prefix="/api/auth", tags=["auth"])

KAUTH = "https://kauth.kakao.com"
KAPI = "https://kapi.kakao.com"

# 테스트가 카카오를 흉내 낼 수 있게 모듈 수준에서 바꿔 끼운다.
http_client_factory = lambda: httpx.AsyncClient(timeout=10.0)  # noqa: E731


class LoginUrlOut(BaseModel):
    url: str


class KakaoIn(BaseModel):
    code: str
    redirect_uri: str


class TokenOut(BaseModel):
    token: str
    nickname: str | None


class MeOut(BaseModel):
    provider: str
    nickname: str | None


def _rest_key() -> str:
    key = get_settings().kakao_rest_key
    if not key:
        raise HTTPException(503, "카카오 로그인이 아직 설정되지 않았습니다. (KAKAO_REST_KEY)")
    return key


@router.get("/kakao/login-url", response_model=LoginUrlOut)
async def kakao_login_url(redirect_uri: str, state: str) -> LoginUrlOut:
    query = urlencode(
        {
            "client_id": _rest_key(),
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "state": state,
        }
    )
    return LoginUrlOut(url=f"{KAUTH}/oauth/authorize?{query}")


@router.post("/kakao", response_model=TokenOut)
async def kakao_login(session: SessionDep, payload: KakaoIn) -> TokenOut:
    settings = get_settings()
    data = {
        "grant_type": "authorization_code",
        "client_id": _rest_key(),
        "redirect_uri": payload.redirect_uri,
        "code": payload.code,
    }
    # 콘솔 [보안] 에서 Client Secret 을 활성화했으면 필수, 아니면 없어도 된다.
    if settings.kakao_client_secret:
        data["client_secret"] = settings.kakao_client_secret

    async with http_client_factory() as client:
        token_res = await client.post(f"{KAUTH}/oauth/token", data=data)
        if token_res.status_code != 200:
            # code 만료(재사용·10분 경과)가 대부분 — 사용자에게는 재시도만 안내한다
            raise HTTPException(401, "카카오 로그인에 실패했어요. 다시 시도해 주세요.")
        access_token = token_res.json().get("access_token")
        if not access_token:
            raise HTTPException(401, "카카오 로그인에 실패했어요. 다시 시도해 주세요.")

        me_res = await client.get(
            f"{KAPI}/v2/user/me", headers={"Authorization": f"Bearer {access_token}"}
        )
        if me_res.status_code != 200:
            raise HTTPException(401, "카카오 사용자 정보를 가져오지 못했어요. 다시 시도해 주세요.")
        me = me_res.json()

    provider_uid = str(me.get("id") or "")
    if not provider_uid:
        raise HTTPException(401, "카카오 사용자 정보를 가져오지 못했어요. 다시 시도해 주세요.")
    # 닉네임 동의 항목이 꺼져 있으면 없다 — 없어도 가입은 진행한다
    nickname = ((me.get("kakao_account") or {}).get("profile") or {}).get("nickname") or (
        me.get("properties") or {}
    ).get("nickname")

    user = await upsert_user(session, "kakao", provider_uid, nickname)
    token = issue_token(user, settings)
    await session.commit()
    return TokenOut(token=token, nickname=user.nickname)


@router.get("/me", response_model=MeOut)
async def me(user: CurrentUser) -> MeOut:
    return MeOut(provider=user.provider, nickname=user.nickname)
