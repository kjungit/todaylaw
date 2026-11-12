"""소셜 로그인 — 카카오·구글.

흐름 (웹과 API 가 다른 도메인이라 코드 교환은 API 가 맡는다):
  1. 웹이 GET /api/auth/{provider}/login-url 로 인가 주소를 받아 공급자로 보낸다.
     (클라이언트 키를 웹 번들에 넣지 않기 위해 API 가 조립한다)
  2. 공급자가 웹의 redirect_uri(/login/{provider})로 code 를 돌려준다.
  3. 웹이 POST /api/auth/{provider} 로 code 를 보내면, API 가 공급자와 교환해
     (client_secret 은 서버에만 있다) 사용자를 upsert 하고 같은 JWT 를 발급한다.

redirect_uri 는 각 콘솔에 등록된 값만 동작한다 — 등록 안 된 주소는 공급자가
거부하므로 여기서 따로 막지 않는다. 구글은 이메일을 받지 않는다(scope: openid profile).
"""

from __future__ import annotations

import logging
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import delete, select

from app.auth import CurrentUser, is_admin, issue_token, upsert_user
from app.config import get_settings
from app.db import SessionDep
from app.models import Reaction, User
from app.routers.reactions import _recount

router = APIRouter(prefix="/api/auth", tags=["auth"])
logger = logging.getLogger(__name__)

KAUTH = "https://kauth.kakao.com"
KAPI = "https://kapi.kakao.com"
GOOGLE_AUTH = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO = "https://openidconnect.googleapis.com/v1/userinfo"

# 테스트가 공급자 서버를 흉내 낼 수 있게 모듈 수준에서 바꿔 끼운다.
http_client_factory = lambda: httpx.AsyncClient(timeout=10.0)  # noqa: E731


class LoginUrlOut(BaseModel):
    url: str


class CodeIn(BaseModel):
    """인가 코드 교환 요청 — 카카오·구글 공통."""

    code: str
    redirect_uri: str


class TokenOut(BaseModel):
    token: str
    nickname: str | None


class MeOut(BaseModel):
    provider: str
    nickname: str | None
    is_admin: bool = False  # 관리자 페이지(/admin/posts) 링크를 보여줄지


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
async def kakao_login(session: SessionDep, payload: CodeIn) -> TokenOut:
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
            logger.warning(
                "카카오 토큰 교환 실패 %s: %s", token_res.status_code, token_res.text[:300]
            )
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


def _google_keys() -> tuple[str, str]:
    settings = get_settings()
    if not settings.google_client_id or not settings.google_client_secret:
        raise HTTPException(
            503, "구글 로그인이 아직 설정되지 않았습니다. (GOOGLE_CLIENT_ID/SECRET)"
        )
    return settings.google_client_id, settings.google_client_secret


@router.get("/google/login-url", response_model=LoginUrlOut)
async def google_login_url(redirect_uri: str, state: str) -> LoginUrlOut:
    client_id, _ = _google_keys()
    query = urlencode(
        {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            # 이메일은 받지 않는다 (개인정보처리방침: 소셜 계정 고유번호·닉네임만)
            "scope": "openid profile",
            "state": state,
        }
    )
    return LoginUrlOut(url=f"{GOOGLE_AUTH}?{query}")


@router.post("/google", response_model=TokenOut)
async def google_login(session: SessionDep, payload: CodeIn) -> TokenOut:
    client_id, client_secret = _google_keys()
    data = {
        "grant_type": "authorization_code",
        "client_id": client_id,
        "client_secret": client_secret,
        "redirect_uri": payload.redirect_uri,
        "code": payload.code,
    }

    async with http_client_factory() as client:
        token_res = await client.post(GOOGLE_TOKEN, data=data)
        if token_res.status_code != 200:
            # 사유는 서버 로그로만 — invalid_client(시크릿 오타)·redirect_uri_mismatch 구분용
            logger.warning(
                "구글 토큰 교환 실패 %s: %s", token_res.status_code, token_res.text[:300]
            )
            raise HTTPException(401, "구글 로그인에 실패했어요. 다시 시도해 주세요.")
        access_token = token_res.json().get("access_token")
        if not access_token:
            raise HTTPException(401, "구글 로그인에 실패했어요. 다시 시도해 주세요.")

        me_res = await client.get(
            GOOGLE_USERINFO, headers={"Authorization": f"Bearer {access_token}"}
        )
        if me_res.status_code != 200:
            raise HTTPException(401, "구글 사용자 정보를 가져오지 못했어요. 다시 시도해 주세요.")
        me = me_res.json()

    provider_uid = str(me.get("sub") or "")
    if not provider_uid:
        raise HTTPException(401, "구글 사용자 정보를 가져오지 못했어요. 다시 시도해 주세요.")
    nickname = me.get("name") or me.get("given_name")

    settings = get_settings()
    user = await upsert_user(session, "google", provider_uid, nickname)
    token = issue_token(user, settings)
    await session.commit()
    return TokenOut(token=token, nickname=user.nickname)


@router.get("/me", response_model=MeOut)
async def me(user: CurrentUser) -> MeOut:
    return MeOut(provider=user.provider, nickname=user.nickname, is_admin=is_admin(user))


@router.delete("/me", status_code=204)
async def withdraw(session: SessionDep, user: CurrentUser) -> None:
    """탈퇴 — 계정과 반응 기록을 지체 없이 삭제하고 좋아요·싫어요 수를 다시 센다.

    개인정보 처리방침 3절의 약속이다. 반응은 FK ON DELETE CASCADE 로 함께 지워지고,
    비정규화 집계(reaction_counts)는 대상별로 재계산해야 숫자가 맞는다.
    """
    targets = (
        await session.execute(
            select(Reaction.target_type, Reaction.target_id).where(Reaction.user_id == user.id)
        )
    ).all()
    await session.execute(delete(User).where(User.id == user.id))
    await session.flush()
    for target_type, target_id in targets:
        await _recount(session, target_type, target_id)
    await session.commit()
