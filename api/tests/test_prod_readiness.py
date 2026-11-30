"""운영 배포 전 점검 — KST 날짜, 운영 기본값 거부, DB 접속 문자열, 좋아요 끄기."""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest
from pydantic import ValidationError

from app import clock
from app.config import DEV_JWT_SECRET, Settings, normalize_db_url
from app.db import engine_options, is_read

PROD_OK = {
    "app_env": "prod",
    "jwt_secret": "s3cret-for-prod-with-32-bytes-or-more!",
    "site_url": "https://todaylaw.kr",
    "cors_origins": "https://todaylaw.kr,https://www.todaylaw.kr",
    "database_url": "postgresql://u:p@x.pooler.supabase.com:6543/postgres",
}


def _settings(**kw) -> Settings:
    return Settings(_env_file=None, **kw)


def test_today_is_korean_date_even_when_utc_is_yesterday(monkeypatch):
    # UTC 10/31 23:30 = KST 11/1 08:30 — 텔레그램 아침 요약 시각
    fixed = datetime(2026, 10, 31, 23, 30, tzinfo=UTC)

    class FakeDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return fixed.astimezone(tz) if tz else fixed

    monkeypatch.setattr(clock, "datetime", FakeDatetime)
    assert clock.today_kst() == date(2026, 11, 1)


def test_prod_accepts_real_values():
    s = _settings(**PROD_OK)
    assert s.is_prod
    assert s.cors_origin_list == ["https://todaylaw.kr", "https://www.todaylaw.kr"]
    assert s.reactions_on is False  # 명시하지 않으면 운영 기본은 꺼짐


def test_prod_reactions_on_with_login():
    # 카카오 로그인이 설정돼 있으면 운영에서도 반응을 켤 수 있다 (JWT 전용)
    s = _settings(**PROD_OK, reactions_enabled=True, kakao_rest_key="k" * 32)
    assert s.reactions_on is True


@pytest.mark.parametrize(
    "override, needle",
    [
        ({"jwt_secret": DEV_JWT_SECRET}, "JWT_SECRET"),
        # HS256 키는 32바이트 이상 (RFC 7518) — 짧으면 토큰 위조가 쉽다
        ({"jwt_secret": "short-secret"}, "32자"),
        ({"site_url": "http://localhost:3000"}, "SITE_URL"),
        # 엔진은 지연 연결이라 localhost DB 로도 기동은 된다 — 그래서 여기서 잡아야 한다
        ({"database_url": "postgresql+asyncpg://u:p@localhost:5432/d"}, "DATABASE_URL"),
        ({"cors_origins": "http://localhost:3000"}, "CORS_ORIGINS"),
        ({"cors_origins": ""}, "CORS_ORIGINS"),
        # 운영에서 반응을 켜려면 로그인(카카오 키)이 있어야 한다
        ({"reactions_enabled": True}, "KAKAO_REST_KEY"),
    ],
)
def test_prod_rejects_dev_defaults(override, needle):
    with pytest.raises(ValidationError, match=needle):
        _settings(**{**PROD_OK, **override})


def test_dev_keeps_defaults():
    s = _settings()
    assert not s.is_prod
    assert s.reactions_on is True
    assert "http://localhost:3000" in s.cors_origin_list


@pytest.mark.parametrize(
    "raw, expected",
    [
        (
            "postgresql://u:p@host:5432/postgres?sslmode=require",
            "postgresql+psycopg://u:p@host:5432/postgres?sslmode=require",
        ),
        # 원격 DB 는 암호화를 강제한다 · 로컬은 그대로
        ("postgres://u:p@host/db", "postgresql+psycopg://u:p@host/db?sslmode=require"),
        ("postgres://u:p@host/db?x=1", "postgresql+psycopg://u:p@host/db?x=1&sslmode=require"),
        ("postgresql://u:p@localhost:5432/db", "postgresql+psycopg://u:p@localhost:5432/db"),
        ("postgresql://u:p@host/db?sslmode=verify-full", "postgresql+psycopg://u:p@host/db?sslmode=verify-full"),
        # 예전 asyncpg 표기로 저장된 운영 값도 그대로 쓸 수 있다
        ("postgresql+asyncpg://u:p@h/db?ssl=require", "postgresql+psycopg://u:p@h/db?sslmode=require"),
    ],
)
def test_normalize_db_url(raw, expected):
    assert normalize_db_url(raw) == expected


def test_transaction_pooler_disables_prepared_statement_cache():
    pooler = _settings(database_url="postgresql://u:p@x.pooler.supabase.com:6543/postgres")
    args = engine_options(pooler)["connect_args"]
    assert args["prepare_threshold"] is None

    session = _settings(database_url="postgresql://u:p@x.pooler.supabase.com:5432/postgres")
    assert "prepare_threshold" not in engine_options(session)["connect_args"]


def test_only_public_get_uses_read_session():
    assert is_read("GET", "/api/items/law/1") and is_read("GET", "/api/popular")
    for method, path in [
        ("POST", "/api/items/law/1/reactions"),
        ("GET", "/api/admin/posts"),
        ("GET", "/api/auth/me"),
        ("GET", "/api/reactions/me"),
        ("GET", "/api/lawsuit"),
    ]:
        assert not is_read(method, path), path
