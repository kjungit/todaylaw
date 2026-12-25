# 오늘의 법 — 개발 가이드

로컬 실행 · 구조 · 배치 · 운영 설정 · 테스트. 서비스 소개는 [README](README.md), 운영 인프라(배포 · 비밀값)는 [infra/README.md](infra/README.md).

---

## 빠른 시작

```bash
open -a Docker                      # Docker Desktop 기동
cp .env.example .env                # 키는 비워 둬도 됩니다
docker compose up -d db             # PostgreSQL 16

# 백엔드
cd api
uv sync
uv run alembic upgrade head
uv run python -m app.ingest.run --job all     # 픽스처 수집 + 스텁 요약
uv run uvicorn app.main:app --reload --port 8000

# 프론트엔드 (별도 터미널)
cd web
pnpm install
pnpm gen:api                        # FastAPI OpenAPI → TS 타입 생성
pnpm dev
```

- 화면: http://localhost:3000
- API 문서: http://localhost:8000/docs

---

## 구조

```
.docs/         기획 문서 9종 (08_불확실성_검증계획.md 는 착수 전 필독)
.fixtures/    공공 API 응답 샘플 (키 없이 파이프라인을 돌리기 위함)
api/          FastAPI + 수집 배치 (Python 3.12)
web/          Next.js 15 App Router (TypeScript)
```

`api/` 안에서:

| 경로 | 역할 |
|---|---|
| `app/models/` | SQLAlchemy 2.0 — **DB 스키마의 진실 소스** |
| `app/parsers/` | 법제처 목록·본문·**신구법** · 개정문 · 국회 응답 껍데기 |
| `app/ingest/` | 소스 어댑터(fixture/live) + 적재 + 배치 잡 |
| `app/ai/` | 요약기 인터페이스 + 스텁 + Gemini·Claude·OpenAI 호환(Groq·OpenRouter) 구현 |
| `app/routers/` | 조회 API |
| `alembic/` | 마이그레이션 |

`web/` 화면 (디자인은 .docs/06 12절):

| 라우트 | 화면 |
|---|---|
| `/` | 홈 — 오늘 시행 · 오늘 발의 탭 |
| `/date/[YYYY-MM-DD]` | 그날 시행되는 법 전부 |
| `/law/[id]`, `/law/[id]/card` | 법령 상세 · 카드뉴스 만들기 |
| `/bills`, `/bill/[id]` | 발의 법안 (오늘 · 이번주 · 이번달) · 법안 상세 |
| `/calendar` | 월 캘린더 + 날짜별 목록 |
| `/dept`, `/dept/[코드]` | 부처 목록 · 부처별 시행 |
| `/search?q=` | 검색 — 법령명 · 약칭 · 쉬운 이름 · 의안명 · 내용 키워드 (전체 · 법령 · 법안 탭) |
| `/keywords` | 관심 키워드 알림 설정 (지금은 브라우저에만 저장) |
| `/login` | 로그인 (소셜 앱키 발급 전이라 안내만) |
| `/about` | 소개 · 출처 · 면책 |

---

## 동작 모드

`.env` 두 줄이 전부입니다.

| 변수 | 기본값 | 다른 값 | 필요한 키 |
|---|---|---|---|
| `DATA_SOURCE` | `fixture` | `live` | `LAW_API_OC`, `ASSEMBLY_API_KEY` |
| `AI_PROVIDER` | `stub` | `gemini` / `openai` / `groq` / `openrouter` / `claude` / `local`, 쉼표 체인(`openai,gemini`) | `GEMINI_API_KEY` / `OPENAI_API_KEY` / `GROQ_API_KEY` / `OPENROUTER_API_KEY` / `ANTHROPIC_API_KEY` / `LOCAL_LLM_URL`+`LOCAL_LLM_API_KEY` |

전체 조문은 어디에도 저장하지 않습니다. 비교표에 쓰는 **바뀐 조문만** `law_article_diffs` 에 남고,
API 응답 원본도 매핑하지 않은 필드만 `raw_extra` 에 둡니다 (Supabase 무료 500MB 대응).
운영 DB 는 `DATABASE_URL` 을 Supabase 접속 문자열로 바꾸기만 하면 됩니다.

`live`/`claude` 를 골랐는데 키가 비어 있으면 **기동 시점에 실패**합니다.
런타임에 조용히 빈 응답을 받는 것보다 낫기 때문입니다.

---

## 배치

```bash
uv run python -m app.ingest.run --job law_sync     # 시행일 목록 · 신구법 비교표 · 법령 위계
uv run python -m app.ingest.run --job bill_sync    # 의안·제안이유·발의자 (live 기본: 최근 14일, --since 로 조정)
uv run python -m app.ingest.run --job assembly_extra  # 의안 전체의 심사 단계 · 통과 뒤 공포 · 입법예고 · 본회의 표결 · 청원 (--vote-budget 로 의원별 표결 건수)
uv run python -m app.ingest.run --job ai_summary   # 요약 생성 (신규만)
uv run python -m app.ingest.run --job all          # 전부

uv run python -m app.ingest.run --job law_sync --ef-yd 20261001~20261031
```

운영에서는 Cloud Scheduler 가 이 CLI 를 Cloud Run Job 으로 단발 실행합니다(Celery·Redis 없음).
모든 실행은 `sync_runs` 에 기록되고, 개별 항목 실패는 `ingest_failures` 로 격리됩니다
(배치 전체가 죽지 않습니다). 상태는 `GET /api/health/sync` 로 확인하며,
화면 하단에도 마지막 동기화 시각이 노출됩니다.

---

## 배포 · 운영 (.docs/09 5·7절)

| 구성 | 위치 | 비고 |
|---|---|---|
| CI | `.github/workflows/ci-{api,web,smoke}.yml` | PR 에서만, 바뀐 폴더만. api(ruff · alembic upgrade+check · pytest) · web(tsc · build) / 운영 PR(→ main)에서만 smoke(픽스처로 API · 웹 기동 → Playwright) · API 이미지 빌드. 같은 검사를 로컬에서: `scripts/ci-local.sh` |
| API 이미지 | `api/Dockerfile` | Cloud Run 서비스(uvicorn)와 Cloud Run Job(배치)이 같은 이미지. 배치는 command 만 덮어씀 |
| 화면 캐시 무효화 | `web/app/api/revalidate` | 배치가 끝나면 `POST {SITE_URL}/api/revalidate` (헤더 `x-revalidate-secret`). `REVALIDATE_SECRET` 이 비면 건너뜀 |

### 운영 환경변수 체크리스트

`APP_ENV=prod` 면 아래 개발용 기본값이 남아 있을 때 API 가 **기동하지 않습니다** (`config.py` `_reject_dev_defaults_in_prod`).

| 어디 | 변수 | 운영 값 |
|---|---|---|
| API · Job | `APP_ENV` | `prod` — 이미지에 기본값으로 박혀 있어 따로 안 넣어도 됨 (`/docs` 닫힘, `X-Dev-User` 스텁 차단) |
| API · Job | `DATABASE_URL` | Supabase **풀러** 주소. API 는 6543(트랜잭션)도 되고, `alembic` 은 5432(세션)로. localhost 면 기동 거부 |
| API · Job | `SITE_URL` · `REVALIDATE_SECRET` | 웹 주소 · 웹과 같은 비밀값 |
| API | `CORS_ORIGINS` | `https://todaylaw.site,https://www.todaylaw.site` |
| API · Job | `JWT_SECRET` | 임의의 긴 값 |
| Job | `LAW_API_OC` · `ASSEMBLY_API_KEY` · AI 키 · 텔레그램 | 수집 · 요약 · 발송용 (이미지에 `DATA_SOURCE=live` 가 박혀 있어 API 서비스에도 공공 API 키는 필요) |
| API | `KAKAO_REST_KEY` · `KAKAO_CLIENT_SECRET` · `GOOGLE_CLIENT_ID` · `GOOGLE_CLIENT_SECRET` · `REACTIONS_ENABLED=true` | 소셜 로그인 · 반응 켜기 (`REACTIONS_ENABLED=true` 는 `KAKAO_REST_KEY` 가 있어야 기동) |
| Vercel | `NEXT_PUBLIC_SITE_URL` · `NEXT_PUBLIC_API_BASE` | Production 빌드에서 비면 빌드가 실패한다 (`web/lib/env.ts`). Preview·로컬은 localhost 기본값 |
| Vercel | `NEXT_PUBLIC_SITE_DOMAIN` · `NEXT_PUBLIC_CONTACT_EMAIL` · `NEXT_PUBLIC_OPERATOR_NAME` · `NEXT_PUBLIC_POLICY_EFFECTIVE` · `REVALIDATE_SECRET` | 카드 하단 도메인 · 문의 메일 · 운영자(처리방침 책임자, 법정 필수) · 약관 시행일(비면 "초안" 표시) · Job 과 같은 비밀값 |
| Vercel | `NEXT_PUBLIC_REACTIONS_ENABLED=true` · `NEXT_PUBLIC_KAKAO_JS_KEY` · `NEXT_PUBLIC_GA_ID` | 반응 UI · 카카오톡 공유 · GA (비면 GA 미로드) |

"오늘"은 서버 시간대와 무관하게 **한국 날짜**입니다 (`app/clock.py` `today_kst`, `web/lib/format.ts` `todayIso`).
Cloud Scheduler 트리거는 시간대를 `Asia/Seoul` 로 만드세요.

### Cloud Run · DB 연결 수

Supabase 무료(Nano) 한도: 풀러 클라이언트 연결 **200**, 그 뒤 실제 Postgres 연결(pool size) **15**, 직접 연결 60.
API 인스턴스 하나는 연결을 최대 `DB_POOL_SIZE + DB_MAX_OVERFLOW` = 10개 엽니다.

| 설정 | 값 | 이유 |
|---|---|---|
| API `DATABASE_URL` 포트 | **6543 (트랜잭션)** | 5432(세션)는 클라이언트 하나가 Postgres 연결 하나를 쥐어, 인스턴스 2개(20개)만 떠도 pool size 15 를 넘는다 |
| API 최대 인스턴스 | **10** | 10 × 10 = 100. 배치 Job · `alembic` · 대시보드 몫을 남기고 200 안쪽 |
| API 인스턴스당 동시 요청 | **40** | 기본 80 이면 한 인스턴스에서 연결 10개를 80개가 기다린다. 낮추면 더 일찍 인스턴스를 늘린다 |
| API CPU · 메모리 | 1 · 512MB | 부하 테스트 기준. 이 사양 하나로 API 직접 요청 초당 약 50건에서 CPU 100% |
| API 최소 인스턴스 | 0 | 비용 우선. 첫 요청 지연(콜드 스타트)이 문제면 1 |

- 최대 인스턴스를 늘리려면 `인스턴스 수 × 10 ≤ 200 − 여유분` 을 지키거나 `DB_POOL_SIZE` 를 줄이세요.
- 트랜잭션 모드여도 Postgres 에서 동시에 도는 쿼리는 15개까지입니다. 인스턴스를 늘리면 API CPU 는 풀리지만 DB 는 그대로라, 느린 쿼리가 다시 생기면 전체가 함께 느려집니다.
- 조회가 몰리는 목록 API 의 앞쪽 페이지는 인스턴스 메모리에 60초 캐시됩니다(`API_CACHE_TTL`, `api/app/cache.py`). 검색어·상세처럼 키가 무한한 경로와 깊은 offset 은 캐시하지 않습니다. 데이터가 하루 한 번 바뀌는 대신 배치 직후 최대 60초 이전 데이터가 보일 수 있습니다.
- 부하 테스트(더미 법령 · 법안 각 5만 건, 사용자 500명): 웹 경유 실패 0.03% · p95 4.3초, 캐시 없이 API 직접이면 인스턴스 하나로 실패 11%. 로컬 Postgres 로 잰 값이라 공유 CPU 인 Nano 에서는 더 느릴 수 있습니다.

Cloud Run Job 예시 (Cloud Scheduler 가 트리거):

```bash
python -m app.ingest.run --job all               # 06:00 법령·의안·요약 → 끝나면 화면 캐시 무효화
python -m app.ingest.run --job telegram_digest   # 08:00
alembic upgrade head                             # 배포 전 수동 (자동 실행하지 않음)
```

### DB 용량

Supabase 무료 한도는 500MB 입니다. 개발 DB 실측(2026-10)으로 추정하면 지금 47MB, **1년에 약 120MB** 씩 늘어 3년 반쯤 뒤 한도에 닿습니다.

| 항목 | 1년 증가 | 근거 |
|---|---|---|
| 비교표 (`law_article_diffs`) | ~90MB | 법령 버전 월 ~500건 × 버전당 평균 13행 × 행당 ~1.1KB (인덱스 포함) |
| AI 요약 | ~20MB | 법령 · 의안 전부 요약 시 |
| 의안 · 상태 기록 | ~12MB | 의안 연 ~8,800건 |

- 법령 데이터는 한 달치(10월, 하루 379건이 몰린 날 포함)로 잰 값이라 실제 증가 속도는 다를 수 있습니다.
- 배치가 끝날 때마다 DB 크기를 출력하고, `DB_SIZE_LIMIT_MB`(기본 500)의 80% 를 넘으면 운영 보고에 ⚠️ 로 알립니다 (`app/notify/db_size.py`).

---

## 텔레그램 채널 (.docs/07 11절)

정책: **아침 요약 1건 + 관리자가 고른 2~3건**. 하루 수십 건이라 전건 자동 발송은 하지 않습니다.

```bash
uv run python -m app.ingest.run --job telegram_digest   # 08:00. 'all' 에는 포함되지 않음
```

1. 채널에 오늘 시행 요약 (법률 위주 10건 + 전체 보기 링크). 0건이면 보내지 않습니다.
2. 관리자 DM 에 후보 목록 + 인라인 `발송` 버튼.
3. 버튼 → `POST /api/telegram/webhook` → 캡처 이미지와 캡션을 채널에 `sendPhoto` → 버튼이 `✅ 발송됨` 으로 바뀜.

- 웹훅은 `X-Telegram-Bot-Api-Secret-Token` 과 **관리자 chat_id** 를 모두 확인합니다. 하나라도 빠지면 누구나 채널에 올릴 수 있습니다.
- `posted_at IS NULL` 조건부 UPDATE 로 선점 → 재실행·중복 탭에도 한 번만 발송. 발송 실패면 선점을 풀어 다시 누를 수 있습니다.
- 기본은 `TELEGRAM_MODE=stub` (발송 대신 로그). 봇 토큰을 받으면 `.env` 를 채우고
  `setWebhook(url=…/api/telegram/webhook, secret_token=TELEGRAM_WEBHOOK_SECRET)` 을 한 번 호출하세요.

**운영 보고** — 모든 `app.ingest.run` 실행이 끝나면 관리자 DM 으로 결과를 보냅니다 (`app/notify/ops.py`).
잡별 수집·반영·실패 건수, AI 한도 소진, 체인 공급자별 사용량, 예외 메시지가 들어가고
✅ 정상 / ⚠️ 확인 필요 / ❌ 실패 로 구분합니다. `TELEGRAM_OPS_REPORT=problems` 면 ⚠️·❌ 만 보냅니다.

---

## 공유 이미지 (.docs/07 2·10절)

| 경로 | 크기 | 용도 |
|---|---|---|
| `/api/og?type=law&id=901766` | 1200×630 | `og:image` / `twitter:image` (상세 페이지 메타에 연결됨) |
| `/api/og?type=law&id=901766&variant=kakao` | 800×400 | 카카오 SDK 공유용 (앱키 발급 후) |
| `/api/card?type=law&id=901766&n=1..4` | 1080×1350 | 카드뉴스 4장 (표지 · 전후 비교 · 해설 · 정리) — `/law/[id]/card` 에서 저장·공유 |
| `/api/card?type=bill&id=PRC_…&n=1..4` | 1080×1350 | 법안 카드뉴스 3장 (표지 · 해설 · 정리), 본회의 표결을 마쳤으면 정리 앞에 표결까지 4장 |
| `/api/card?type=law&id=901766&n=summary` | 1080×1350 | 요약 1장 (카톡·스토리용, 법안도 지원) |
| `/api/capture?type=law&id=901766` | 1080×1350 | 요약 1장과 같은 이미지 (SNS 게시가 쓰는 주소). 법안은 `&stage=propose` 발의 카드로 고정 · `&n=vote` 정당별 표결 |

`next/og` 는 woff2 를 못 읽으므로 `web/assets/fonts/` 의 Pretendard OTF(SIL OFL)를 직접 로드합니다.
하단 도메인 표기는 `NEXT_PUBLIC_SITE_DOMAIN`(기본 `todaylaw.site`).

---

## 검증 도구 (.docs/08 3절)

키를 받으면 개발 착수 전에 이것부터 돌립니다. 지금은 fixture 로 출력 형식만 확인할 수 있습니다.

```bash
cd api
uv run python -m app.tools.coverage --source live                    # 검증 2 ★ 신구법 커버리지 + 판정
uv run python -m app.tools.coverage --source live --compare-targets  #        target=law vs eflaw
uv run python -m app.tools.hierarchy --source live                   # 검증 2-1 모법 매칭 · 같은 날/다른 날
uv run python -m app.tools.backfill --source live                    # 검증 4 백필 호출량 · 소요일
uv run python -m app.tools.source_check --source live --sample 40      # 검증 5 원본 대조 (본문 · 비교표 · 원문 링크 · 의안 페이지)
uv run python -m app.tools.summary_review --provider gemini --out review.md  # 검증 3 요약 검수표
uv run python -m app.ingest.run --job ai_summary --provider gemini \
  --law-budget 15 --bill-budget 5                                    # 무료 티어: 중요한 것부터
uv run python -m app.ingest.run --job ai_summary --provider gemini,groq,openrouter  # 무료 체인
```

범위는 `--ef-yd 20261001~20270930` 으로 바꿀 수 있습니다(기본: 오늘~1년 후 시행예정).
`summary_review` 는 DB 를 읽으므로 `--job law_sync` 를 먼저 돌려 두세요.

---

## 테스트

```bash
cd api && uv run pytest        # 268개
```

DB 테스트는 `todaylaw_test` 데이터베이스를 매번 새로 만듭니다(개발 DB는 건드리지 않음).

중점 검증 항목:

- `"20260115"` 문자열 → `DATE` 변환, `""`/`"00000000"` 처리
- `법령상세링크` 에서 **인증키 제거** (그대로 노출하면 키 유출)
- 국회 응답의 배열 껍데기 해체 + **HTTP 200 에러**(`RESULT.CODE`) 판별
- `expiry_date` 역채움이 **적재 순서와 무관**하게 맞는지
- 비교표가 **신구법 API** 의 구조문/신조문으로 만들어지는지 (`<신 설>`/`<삭 제>` 판정, 강조 태그 제거)
- 신구법 데이터가 없으면 **개정문 원문으로 폴백**하는지 (`source='raw'`), 이전 버전 본문을 조회하지 않는지
- 모법-하위법령이 **법령명 정확 일치**로만 연결되는지, 하위법령 요약에 모법 맥락이 들어가는지
- `raw_extra` 에 **인증키 박힌 링크가 저장되지 않는지**
- 제안이유가 없으면 AI 요약을 **생성하지 않는지** (환각 방지)

### 웹 스모크 (`web/e2e`)

주요 화면 20개를 모바일(390px) · 데스크톱(1440px)으로 열어 **200 · 콘솔 에러 0 · 모바일 가로 넘침 없음**을 보고, sitemap · robots · 공유 이미지 응답도 확인합니다. CI 의 `smoke` 잡은 Actions 분량을 아끼려고 운영으로 가는 PR(dev → main)에서만 돕니다. 기능 PR 은 머지 전에 로컬에서 CI 와 같은 검사를 돌립니다 — 커밋된 HEAD 를 임시 worktree 에 꺼내 픽스처 API(8100) · 웹 프로덕션 빌드(3100)를 띄우므로 떠 있는 개발 서버와 로컬 DB 를 건드리지 않습니다:

```bash
docker compose up -d db
scripts/ci-local.sh              # api · web · smoke (약 3~4분)
scripts/ci-local.sh web smoke    # 고른 것만 · docker 는 명시할 때만
```

이미 띄운 개발 서버에 스모크만 돌리려면 빠른 시작대로 API · 웹을 띄운 뒤:

```bash
cd web
pnpm exec playwright install chromium   # 처음 한 번 (설치된 크롬을 쓰려면 PW_CHANNEL=chrome)
pnpm test:smoke                         # 다른 주소면 SMOKE_BASE_URL=http://localhost:3010
```

없는 법령 주소는 404 화면과 `noindex` 가 붙지만 상태 코드는 200 입니다 — 루트 `loading.tsx` 로 응답이 스트리밍되는 Next.js 동작입니다.

---

## 설계 원칙

**1. 덮어쓰기 금지.** 법령이 개정되면 `law_versions` 에 행을 추가합니다.
버전 이력이 있어야 개정 이력과 `expiry_date` 체인을 보여줄 수 있습니다.

**2. 사실과 AI 생성물의 분리.** `ai_summaries` 테이블에는 시행일·처리상태 같은
사실 필드가 **컬럼으로 존재하지 않습니다.** API 응답도 `fact` / `ai` 로 나눠 내려주고,
`ai` 가 `null` 이면 프론트는 정식명칭만 노출하고 면책 문구도 붙이지 않습니다.

**3. 폴백은 정상 경로.** 신구법 데이터가 없는 법령이 있습니다(`존재여부 N`, 공포 단위 매칭 실패).
그때는 개정문 원문을 그대로 보여주며, 그 화면도 함께 만들어져 있습니다.

**4. 수집과 서빙의 분리.** 공공 API 가 느리거나 죽어도 사용자 서비스는 영향받지 않습니다.

---

## 아직 안 된 것

법제처·국회 API 는 실호출로 스펙을 확정했고(.docs/03, 결과는 .docs/08 6절), Gemini 무료 키로 요약 경로도 확인했습니다.

### 결제 · 키 발급 후

| 항목 | 막고 있는 것 |
|---|---|
| AI 요약 전체 실행 (예산 없이 `--job ai_summary`) | 유료 AI 키 (Gemini 또는 Claude) |
| 소셜 로그인 + JWT, 반응 실인증, 키워드 서버 저장 | 카카오 · 네이버 · 구글 OAuth 앱키 + 도메인 (현재는 `X-Dev-User` 스텁 — 운영에서는 좋아요/싫어요를 끔) |
| 카카오톡 공유 버튼 | 카카오 JS 키 (현재는 기기 공유 시트 → 링크 복사) |
| 키워드 알림 발송 (08:00 매칭 + Web Push) | 로그인 + HTTPS 배포 |
| 텔레그램 채널 포스팅 · 운영 보고 DM | 봇 토큰 (@BotFather) + 관리자 chat_id |

### 계정 · 운영

| 항목 | 메모 |
|---|---|
| Supabase · Cloud Run + Scheduler · Vercel + 도메인 · Sentry | CI · 도커 이미지는 준비됨. 배포(CD)·인프라 스크립트는 없음 — 콘솔에서 수동 |
| Sentry | `SENTRY_DSN` 자리만 있고 SDK 미설치. `/privacy` 처리위탁 목록에는 올라가 있음 — 설치하거나 문구에서 빼기 |
| 백업 · 모니터링 | Supabase 무료 티어는 PITR 없음 → `pg_dump` 주기 실행. `/api/health/sync` 업타임 체크 · Job 실패 알림 |
| 문의 이메일 · 서비스 도메인 | `NEXT_PUBLIC_CONTACT_EMAIL`, `NEXT_PUBLIC_SITE_DOMAIN`, `NEXT_PUBLIC_SITE_URL` |
| 이용약관 · 개인정보 처리방침 | 초안은 `/terms` · `/privacy` 에 있음 (.docs/10). 공개 전에 운영자 이름 · 시행일만 채우면 됨 |
| 법제처 운영계정 트래픽 상향 | 출시 전 |
