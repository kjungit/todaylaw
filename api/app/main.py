"""FastAPI 앱.

Ingestion 과 API 서버는 분리돼 있다(같은 코드베이스지만 프로세스가 다르다).
공공 API 가 느리거나 죽어도 사용자 서비스는 영향받지 않는다.
"""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.redact import install_log_redaction
from app.routers import (
    bills,
    calendar,
    health,
    items,
    laws,
    reactions,
    search,
    sitemap,
    telegram,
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
)

app.add_middleware(
    CORSMiddleware,
    # 로컬 개발용. 배포 시 실제 도메인으로 좁힐 것.
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for router in (
    laws.router,
    bills.router,
    calendar.router,
    items.router,
    search.router,
    sitemap.router,
    reactions.router,
    health.router,
    telegram.router,
):
    app.include_router(router)


@app.get("/", tags=["meta"])
async def root() -> dict[str, str]:
    return {
        "service": "오늘의 법",
        "docs": "/docs",
        "openapi": "/openapi.json",
        "data_source": settings.data_source,
        "ai_provider": settings.ai_provider,
    }
