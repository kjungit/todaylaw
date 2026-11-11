# API 서버와 수집 배치가 같은 이미지를 쓴다 (.docs/09 7절).
#   Cloud Run 서비스:  기본 CMD (uvicorn)
#   Cloud Run Job:     command 를 덮어써서 배치 실행
#                      python -m app.ingest.run --job all
#                      python -m app.ingest.run --job telegram_digest
#   마이그레이션:       alembic upgrade head  (배포 전 수동, 자동 실행 X)
# APP_ENV=prod 를 이미지에 박는다 — 배포 때 빠뜨리면 /docs 공개·개발용 스텁 로그인이 켜진 채
# "정상" 기동하기 때문. 서비스·Job 모두 JWT_SECRET·SITE_URL·CORS_ORIGINS·DATABASE_URL 이 필요하다.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH" \
    PORT=8080 \
    DATA_SOURCE=live \
    APP_ENV=prod

COPY --from=ghcr.io/astral-sh/uv:0.5 /uv /usr/local/bin/uv

WORKDIR /srv/api

# 의존성 레이어를 먼저 — 코드만 바뀌면 이 레이어는 캐시를 탄다
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY alembic.ini ./
COPY alembic ./alembic
COPY app ./app

RUN useradd --system --uid 10001 app
USER app

EXPOSE 8080
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --proxy-headers"]
