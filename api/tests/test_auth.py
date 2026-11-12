"""카카오 로그인(app/routers/auth.py)과 JWT(app/auth.py).

카카오 서버는 httpx MockTransport 로 흉내 낸다 — 실제 네트워크는 쓰지 않는다.
"""

from __future__ import annotations

from datetime import date

import httpx
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.auth import decode_token, issue_token, upsert_user
from app.config import get_settings
from app.db import get_session
from app.main import app
from app.models import Bill, Law
from app.models.enums import BillStatus
from app.routers import auth as auth_router

KAKAO_ME = {
    "id": 4040404040,
    "kakao_account": {"profile": {"nickname": "준"}},
}


GOOGLE_ME = {"sub": "109876543210987654321", "name": "준구글"}


def _kakao_mock(request: httpx.Request) -> httpx.Response:
    if request.url.host == "oauth2.googleapis.com" and request.url.path == "/token":
        body = dict(pair.split("=", 1) for pair in request.content.decode().split("&"))
        if body.get("code") != "good-code":
            return httpx.Response(400, json={"error": "invalid_grant"})
        return httpx.Response(200, json={"access_token": "google-at", "token_type": "Bearer"})
    if request.url.host == "openidconnect.googleapis.com" and request.url.path == "/v1/userinfo":
        assert request.headers["authorization"] == "Bearer google-at"
        return httpx.Response(200, json=GOOGLE_ME)
    if request.url.path == "/oauth/token":
        body = dict(pair.split("=", 1) for pair in request.content.decode().split("&"))
        if body.get("code") != "good-code":
            return httpx.Response(400, json={"error": "invalid_grant"})
        return httpx.Response(200, json={"access_token": "kakao-at", "token_type": "bearer"})
    if request.url.path == "/v2/user/me":
        assert request.headers["authorization"] == "Bearer kakao-at"
        return httpx.Response(200, json=KAKAO_ME)
    return httpx.Response(404)


@pytest_asyncio.fixture
async def client(session, monkeypatch):
    monkeypatch.setattr(get_settings(), "kakao_rest_key", "rest-key")
    monkeypatch.setattr(get_settings(), "kakao_client_secret", "secret")
    monkeypatch.setattr(get_settings(), "google_client_id", "google-id")
    monkeypatch.setattr(get_settings(), "google_client_secret", "google-secret")
    monkeypatch.setattr(
        auth_router,
        "http_client_factory",
        lambda: httpx.AsyncClient(transport=httpx.MockTransport(_kakao_mock)),
    )

    async def _override():
        yield session

    app.dependency_overrides[get_session] = _override
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()


async def test_login_url_carries_key_redirect_and_state(client):
    res = await client.get(
        "/api/auth/kakao/login-url",
        params={"redirect_uri": "http://localhost:3000/login/kakao", "state": "nonce42"},
    )
    assert res.status_code == 200
    url = res.json()["url"]
    assert url.startswith("https://kauth.kakao.com/oauth/authorize?")
    assert "client_id=rest-key" in url
    assert "state=nonce42" in url
    assert "redirect_uri=http%3A%2F%2Flocalhost%3A3000%2Flogin%2Fkakao" in url


async def test_login_url_without_key_is_503(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "kakao_rest_key", None)
    res = await client.get("/api/auth/kakao/login-url", params={"redirect_uri": "x", "state": "s"})
    assert res.status_code == 503


async def test_kakao_login_issues_token_and_reuses_account(client, session):
    payload = {"code": "good-code", "redirect_uri": "http://localhost:3000/login/kakao"}
    first = await client.post("/api/auth/kakao", json=payload)
    assert first.status_code == 200
    assert first.json()["nickname"] == "준"

    claims = decode_token(first.json()["token"])
    assert claims is not None and claims["provider"] == "kakao"

    # 같은 카카오 계정으로 다시 로그인 — 새 사용자를 만들지 않는다
    second = await client.post("/api/auth/kakao", json=payload)
    assert decode_token(second.json()["token"])["sub"] == claims["sub"]

    headers = {"Authorization": f"Bearer {first.json()['token']}"}
    me = await client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json() == {"provider": "kakao", "nickname": "준", "is_admin": False}


async def test_bad_code_is_401_with_korean_message(client):
    res = await client.post(
        "/api/auth/kakao", json={"code": "bad", "redirect_uri": "http://localhost:3000/login/kakao"}
    )
    assert res.status_code == 401
    assert "다시 시도" in res.json()["detail"]


async def test_reactions_accept_jwt(client, session):
    session.add(Law(law_id="901766", name="도로교통법"))
    user = await upsert_user(session, "kakao", "4040404040", "준")
    await session.commit()
    token = issue_token(user)
    res = await client.post(
        "/api/reactions",
        headers={"Authorization": f"Bearer {token}"},
        json={"target_type": "law", "target_id": "901766", "reaction": 1},
    )
    assert res.status_code == 200
    assert res.json()["counts"]["likes"] == 1


async def test_my_reactions_have_title(client, session):
    """마이페이지 목록 — 최신순 + 대상 제목 포함 (지워진 대상은 title=None)."""
    session.add(Law(law_id="901766", name="도로교통법"))
    ghost = Bill(
        bill_id="GHOST-BILL",
        name="사라질 법안",
        propose_date=date(2026, 10, 1),
        status=BillStatus.unknown,
    )
    session.add(ghost)
    user = await upsert_user(session, "kakao", "4040404040", "준")
    await session.commit()
    token = issue_token(user)
    auth = {"Authorization": f"Bearer {token}"}
    for target_type, target_id in (("law", "901766"), ("bill", "GHOST-BILL")):
        res = await client.post(
            "/api/reactions",
            headers=auth,
            json={"target_type": target_type, "target_id": target_id, "reaction": 1},
        )
        assert res.status_code == 200
    # 반응을 남긴 뒤 대상이 지워진 경우 — 목록에는 남되 제목이 없다
    await session.delete(ghost)
    await session.commit()

    res = await client.get("/api/reactions/me", headers=auth)
    assert res.status_code == 200
    by_id = {r["target_id"]: r for r in res.json()}
    assert by_id["901766"]["title"] == "도로교통법"
    assert by_id["GHOST-BILL"]["title"] is None
    assert all(r["reacted_at"] for r in res.json())


async def test_garbage_token_is_401(client):
    res = await client.get("/api/auth/me", headers={"Authorization": "Bearer not-a-jwt"})
    assert res.status_code == 401


async def test_google_login_url_without_email_scope(client):
    res = await client.get(
        "/api/auth/google/login-url",
        params={"redirect_uri": "http://localhost:3000/login/google", "state": "nonce7"},
    )
    assert res.status_code == 200
    url = res.json()["url"]
    assert url.startswith("https://accounts.google.com/o/oauth2/v2/auth?")
    assert "client_id=google-id" in url
    assert "scope=openid+profile" in url  # 이메일은 받지 않는다
    assert "state=nonce7" in url


async def test_google_login_issues_same_jwt(client, session):
    res = await client.post(
        "/api/auth/google",
        json={"code": "good-code", "redirect_uri": "http://localhost:3000/login/google"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["nickname"] == "준구글"
    claims = decode_token(body["token"])
    assert claims["provider"] == "google"


async def test_google_503_without_keys(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "google_client_id", None)
    res = await client.get(
        "/api/auth/google/login-url",
        params={"redirect_uri": "http://localhost:3000/login/google", "state": "x"},
    )
    assert res.status_code == 503


async def test_withdraw_deletes_user_and_recounts(client, session):
    """탈퇴 — 계정·반응 삭제 + 집계에서 빠진다. 같은 소셜 계정으로 다시 오면 새 계정."""
    session.add(Law(law_id="901766", name="도로교통법"))
    user = await upsert_user(session, "kakao", "4040404040", "준")
    other = await upsert_user(session, "kakao", "5050505050", "남")
    await session.commit()
    me = {"Authorization": f"Bearer {issue_token(user)}"}
    them = {"Authorization": f"Bearer {issue_token(other)}"}
    body = {"target_type": "law", "target_id": "901766", "reaction": 1}
    await client.post("/api/reactions", headers=me, json=body)
    res = await client.post("/api/reactions", headers=them, json=body)
    assert res.json()["counts"]["likes"] == 2

    assert (await client.delete("/api/auth/me", headers=me)).status_code == 204

    # 탈퇴한 토큰은 더 이상 통하지 않는다
    assert (await client.get("/api/auth/me", headers=me)).status_code == 401
    # 남은 사람의 표만 집계에 남는다
    res = await client.post("/api/reactions", headers=them, json=body)
    assert res.json()["counts"]["likes"] == 1


async def test_withdraw_preflight_allows_delete(client):
    # 웹(Vercel)과 API(Cloud Run)는 출처가 달라 브라우저가 먼저 OPTIONS 를 보낸다.
    # DELETE 가 허용 목록에 없으면 탈퇴 버튼이 운영에서만 조용히 실패한다.
    res = await client.options(
        "/api/auth/me",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "DELETE",
            "Access-Control-Request-Headers": "authorization",
        },
    )
    assert res.status_code == 200
    assert "DELETE" in res.headers["access-control-allow-methods"]
