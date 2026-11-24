#!/usr/bin/env bash
# CI(.github/workflows/ci.yml)와 같은 검사를 로컬에서 — Actions 무료 분량이 떨어졌거나 머지 전에 미리 볼 때.
#
#   scripts/ci-local.sh            api · web · smoke (기본)
#   scripts/ci-local.sh web smoke  고른 것만
#   scripts/ci-local.sh docker     API 이미지 빌드 (기본에는 안 들어간다 — 느리다)
#
# 커밋된 HEAD 를 임시 worktree 에 꺼내 돌린다 → 작업 중인(커밋 안 한) 변경은 검사에 안 들어가고,
# 떠 있는 개발 서버의 .next · 로컬 DB(todaylaw)도 건드리지 않는다. 스모크용 서버는 8100 · 3100 번.
# 필요: docker compose up -d db (5432), uv, pnpm, Playwright chromium (pnpm exec playwright install chromium)
set -euo pipefail

ROOT=$(git rev-parse --show-toplevel)
STEPS=("$@")
[ ${#STEPS[@]} -eq 0 ] && STEPS=(api web smoke)
has() { [[ " ${STEPS[*]} " == *" $1 "* ]]; }

CI_DB=todaylaw_ci
DB_URL="postgresql+asyncpg://todaylaw:todaylaw@localhost:5432/$CI_DB"
API_PORT=8100
WEB_PORT=3100
WT=$(mktemp -d "${TMPDIR:-/tmp}/todaylaw-ci.XXXXXX")
PIDS=()

step() { printf '\n\033[1;34m▶ %s\033[0m\n' "$*"; }
cleanup() {
  for p in "${PIDS[@]:-}"; do [ -n "$p" ] && kill "$p" 2>/dev/null || true; done
  git -C "$ROOT" worktree remove --force "$WT" 2>/dev/null || rm -rf "$WT"
}
trap cleanup EXIT

psql_admin() { docker exec todaylaw-db psql -q -U todaylaw -d postgres -v ON_ERROR_STOP=1 "$@"; }
fresh_db() {
  psql_admin -c "DROP DATABASE IF EXISTS $CI_DB WITH (FORCE)" -c "CREATE DATABASE $CI_DB"
}

step "HEAD $(git -C "$ROOT" rev-parse --short HEAD) 를 $WT 에 꺼낸다"
git -C "$ROOT" worktree add --detach "$WT" HEAD >/dev/null
docker exec todaylaw-db pg_isready -U todaylaw >/dev/null || {
  echo "로컬 DB 가 꺼져 있어요: docker compose up -d db" >&2
  exit 1
}

if has api; then
  step "api — ruff · 마이그레이션 · pytest"
  (
    cd "$WT/api"
    uv sync --frozen -q
    uv run ruff check app tests
    fresh_db
    DATABASE_URL=$DB_URL uv run alembic upgrade head
    DATABASE_URL=$DB_URL uv run alembic check
    uv run pytest -q # conftest 가 todaylaw_test 를 따로 만든다
  )
fi

if has web || has smoke; then
  step "web — 설치 · 타입 검사 · 빌드"
  (
    cd "$WT/web"
    pnpm install --frozen-lockfile --silent
    pnpm exec tsc --noEmit
    # 스모크용 주소로 빌드한다 — web 단독 검사도 이 빌드로 충분하다
    NEXT_PUBLIC_API_BASE=http://localhost:$API_PORT NEXT_PUBLIC_SITE_URL=http://localhost:$WEB_PORT pnpm build >"$WT/web-build.log" 2>&1 ||
      { tail -n 60 "$WT/web-build.log"; exit 1; }
  )
fi

if has smoke; then
  step "smoke — 픽스처 API($API_PORT) · 웹($WEB_PORT) 띄우고 브라우저 테스트"
  fresh_db
  export DATA_SOURCE=fixture AI_PROVIDER=stub DATABASE_URL=$DB_URL CORS_ORIGINS=http://localhost:$WEB_PORT
  (
    cd "$WT/api"
    uv sync --frozen -q
    uv run alembic upgrade head
    uv run python -m app.ingest.run --job all >/dev/null
  )
  (cd "$WT/api" && exec .venv/bin/uvicorn app.main:app --port $API_PORT >"$WT/api.log" 2>&1) &
  PIDS+=($!)
  for _ in $(seq 1 30); do curl -sf localhost:$API_PORT/api/health/sync >/dev/null && break; sleep 1; done
  curl -sf localhost:$API_PORT/api/health/sync >/dev/null || { tail -n 50 "$WT/api.log"; exit 1; }

  (cd "$WT/web" && exec pnpm exec next start -p $WEB_PORT >"$WT/web.log" 2>&1) &
  PIDS+=($!)
  for _ in $(seq 1 30); do curl -sf localhost:$WEB_PORT >/dev/null && break; sleep 1; done

  (cd "$WT/web" && SMOKE_BASE_URL=http://localhost:$WEB_PORT pnpm test:smoke) || {
    echo "--- api.log"; tail -n 40 "$WT/api.log"; echo "--- web.log"; tail -n 40 "$WT/web.log"; exit 1
  }
fi

if has docker; then
  step "docker — API 이미지 빌드"
  docker build -q -t todaylaw-api:ci "$WT/api" >/dev/null
fi

if has api || has smoke; then psql_admin -c "DROP DATABASE IF EXISTS $CI_DB WITH (FORCE)"; fi
printf '\n\033[1;32m✔ 통과: %s\033[0m\n' "${STEPS[*]}"
