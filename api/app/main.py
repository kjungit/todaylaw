"""FastAPI 앱.

Ingestion 과 API 서버는 분리돼 있다(같은 코드베이스지만 프로세스가 다르다).
공공 API 가 느리거나 죽어도 사용자 서비스는 영향받지 않는다.
"""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.cache import PageCacheMiddleware
from app.config import get_settings
from app.redact import install_log_redaction
from app.routers import (
    admin,
    auth,
    bills,
    calendar,
    health,
    items,
    laws,
    petitions,
    reactions,
    search,
    sitemap,
    telegram,
    views,
)

settings = get_settings()
install_log_redaction()

DESCRIPTION = """발의·시행되는 법을 날짜별로 보여주고 AI가 쉬운 말로 풀어주는 서비스의 API.

**응답 규칙**: 모든 항목은 `fact`(원본값)와 `ai`(AI 생성물)를 분리해 내려줍니다.
`ai` 가 `null` 이면 요약 재료가 없었다는 뜻이고, 프론트는 정식명칭만 노출합니다.
AI 생성물에는 반드시 면책 표기를 붙이세요.
"""

app = FastAPI(
    title="오늘의 법 API",
    version="0.1.0",
    description=DESCRIPTION,
    # 운영에서는 API 문서를 닫는다 (내부 구조 노출 최소화)
    docs_url=None if settings.is_prod else "/docs",
    redoc_url=None if settings.is_prod else "/redoc",
    openapi_url=None if settings.is_prod else "/openapi.json",
)

# 조회가 몰리는 목록 엔드포인트의 앞쪽 페이지만 짧게 캐시한다 (app/cache.py).
# CORS 보다 먼저 add 해야 CORS 가 바깥에 남아 캐시 적중 응답에도 CORS 헤더가 붙는다.
if settings.api_cache_ttl > 0:
    app.add_middleware(PageCacheMiddleware, ttl=settings.api_cache_ttl)

app.add_middleware(
    CORSMiddleware,
    # CORS_ORIGINS — 운영은 웹 도메인만. 쿠키를 쓰지 않으므로 credentials 는 끈다.
    allow_origins=settings.cors_origin_list,
    # DELETE 는 회원 탈퇴(/api/auth/me). 웹과 API 가 다른 출처라 프리플라이트에서 허용돼야 한다.
    allow_methods=["GET", "POST", "PUT", "DELETE"],  # PUT: 관리자 운영 설정
    allow_headers=["Content-Type", "X-Dev-User", "Authorization"],
)

for router in (
    auth.router,
    laws.router,
    bills.router,
    petitions.router,
    calendar.router,
    items.router,
    search.router,
    sitemap.router,
    reactions.router,
    views.router,
    health.router,
    telegram.router,
    admin.router,
):
    app.include_router(router)


@app.get("/", tags=["meta"])
async def root() -> dict[str, str]:
    if settings.is_prod:
        # 운영에서는 수집 모드 · AI 공급자 같은 내부 설정을 내보내지 않는다
        return {"service": "오늘의 법"}
    return {
        "service": "오늘의 법",
        "docs": "/docs",
        "openapi": "/openapi.json",
        "data_source": settings.data_source,
        "ai_provider": settings.ai_provider,
    }


@app.get("/healthz", tags=["meta"])
async def healthz() -> dict[str, str]:
    """생존 확인 (DB 를 보지 않음). 데이터 신선도는 /api/health/sync."""
    return {"status": "ok"}
