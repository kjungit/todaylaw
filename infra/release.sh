#!/bin/bash
# 운영 릴리스 한 번에 — 릴리스 PR(dev → main) 머지부터 배포·확인·태그·GitHub Release 까지.
#   bash infra/release.sh <버전> <릴리스 PR> [옵션]
#   예: bash infra/release.sh 0.5.2 85
#       bash infra/release.sh 0.6.0 90 --rotate-secret --run-batch
#
# 비밀값은 이 맥에 두지 않는다 — Secret Manager(프로젝트 todaylaw)에서 읽는다. 필요한 건 gcloud 로그인뿐.
#   일반 설정: infra/cloudrun/{api,job}.env.yaml · web.build-args (저장소)
#   비밀 이름: infra/cloudrun/{api,job,web}.secrets (값은 Secret Manager, 항상 최신 버전)
#
# 무엇을 배포할지는 PR 의 바뀐 파일로 자동 판단한다 (옵션으로 강제 가능):
#   api/**                    → API 이미지 빌드 · 서비스 · 배치 Job 갱신
#   api/alembic/versions/**   → 운영 DB 마이그레이션 (API 배포 전에)
#   web/**                    → 웹 이미지 빌드 · todaylaw-web 배포
# 옵션:
#   --api / --web / --migrate   자동 판단과 상관없이 실행
#   --no-api / --no-web         자동 판단을 끔
#   --rotate-secret             재검증 시크릿 교체 (웹 배포가 있을 때만 — 웹·Job 이 같은 값을 갖도록)
#   --run-batch                 끝나고 배치(all)를 바로 한 번 돌림 (요약 규칙이 바뀌었을 때 등)
#   --no-release                태그·GitHub Release 를 만들지 않음
#   --dry-run                   판단 결과만 보여 주고 아무것도 바꾸지 않음
#
# 이미지 태그는 릴리스 버전과 같다: …/api:v0.5.2, …/web:v0.5.2
# 되돌리기: 끝에 찍히는 '이전 리비전'으로
#   gcloud run services update-traffic todaylaw-web --region asia-northeast3 --to-revisions <리비전>=100
# 중간에 실패하면 거기서 멈춘다. 같은 명령을 다시 실행하면 이미 끝난 머지는 건너뛴다.
set -euo pipefail
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
C=infra/cloudrun
REGION=asia-northeast3
REG=asia-northeast3-docker.pkg.dev/todaylaw/todaylaw
SITE=https://todaylaw.site
API_URL=https://todaylaw-api-264984267856.asia-northeast3.run.app

VER="${1:?버전을 첫 인자로 주세요 (예: 0.5.2)}"; VER="${VER#v}"; TAG="v$VER"
PR="${2:?릴리스 PR 번호를 두 번째 인자로 주세요}"
shift 2
DO_API=auto DO_WEB=auto DO_MIGRATE=auto ROTATE=0 RUN_BATCH=0 RELEASE=1 DRY=0
for a in "$@"; do
  case "$a" in
    --api) DO_API=1 ;; --no-api) DO_API=0 ;;
    --web) DO_WEB=1 ;; --no-web) DO_WEB=0 ;;
    --migrate) DO_MIGRATE=1 ;;
    --rotate-secret) ROTATE=1 ;;
    --run-batch) RUN_BATCH=1 ;;
    --no-release) RELEASE=0 ;;
    --dry-run) DRY=1 ;;
    *) echo "모르는 옵션: $a"; exit 2 ;;
  esac
done

step() { echo; echo "════ $1"; }
yn() { [ "$1" = 1 ] && echo "예" || echo "아니오"; }

# ── 0. 사전 점검 ───────────────────────────────────────────────
step "0. 사전 점검"
[[ "$VER" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo "버전 형식은 X.Y.Z"; exit 2; }
if [ "$RELEASE" = 1 ] && { git rev-parse -q --verify "refs/tags/$TAG" >/dev/null || git ls-remote --exit-code --tags origin "$TAG" >/dev/null 2>&1; }; then
  echo "❌ 태그 $TAG 가 이미 있음 — 버전을 올리거나 --no-release"; exit 1
fi
[ -z "$(git status --porcelain --untracked-files=no)" ] || { echo "❌ 작업 트리에 커밋 안 된 변경이 있음"; git status --short; exit 1; }
for f in api.env.yaml job.env.yaml api.secrets job.secrets web.secrets web.build-args web.cloudbuild.yaml; do
  [ -s "$C/$f" ] || { echo "❌ $C/$f 없음"; exit 1; }
done
secret() { gcloud secrets versions access latest --secret "$1"; }
# "A=A:latest,B=B:latest" — 환경변수 이름과 비밀 이름이 같다
secrets_of() { grep -v '^#' "$C/$1.secrets" | sed '/^$/d' | awk '{printf "%s%s=%s:latest", (NR>1?",":""), $1, $1}'; }
for f in api job web; do
  for s in $(grep -v '^#' "$C/$f.secrets") DATABASE_SESSION_URL; do
    gcloud secrets describe "$s" --format='value(name)' >/dev/null 2>&1 || { echo "❌ Secret Manager 에 $s 없음 (gcloud 로그인 확인)"; exit 1; }
  done
done

PR_JSON=$(gh pr view "$PR" --json state,baseRefName,headRefName,title,url)
STATE=$(jq -r .state <<<"$PR_JSON"); BASE=$(jq -r .baseRefName <<<"$PR_JSON"); HEAD=$(jq -r .headRefName <<<"$PR_JSON")
TITLE=$(jq -r .title <<<"$PR_JSON")
echo "PR #$PR [$STATE] $HEAD → $BASE : $TITLE"
[ "$BASE" = main ] && [ "$HEAD" = dev ] || { echo "❌ 릴리스 PR 은 dev → main 이어야 함"; exit 1; }
if [ "$STATE" = OPEN ]; then
  # CI 가 끝나지 않았거나 실패면 멈춘다
  if ! gh pr checks "$PR" >/dev/null 2>&1; then gh pr checks "$PR" || true; echo "❌ PR 체크가 통과하지 않음"; exit 1; fi
  echo "CI 통과"
fi

FILES=$(gh pr diff "$PR" --name-only)
has() { grep -qE "$1" <<<"$FILES"; }
[ "$DO_API" = auto ] && { has '^api/' && DO_API=1 || DO_API=0; }
[ "$DO_WEB" = auto ] && { has '^web/' && DO_WEB=1 || DO_WEB=0; }
[ "$DO_MIGRATE" = auto ] && { has '^api/alembic/versions/' && DO_MIGRATE=1 || DO_MIGRATE=0; }
[ "$ROTATE" = 1 ] && [ "$DO_WEB" = 0 ] && { echo "❌ --rotate-secret 은 웹 배포와 함께만 (아니면 웹이 옛 값으로 남아 재검증 401)"; exit 1; }

PREV_WEB=$(gcloud run services describe todaylaw-web --region $REGION --format 'value(status.latestReadyRevisionName)')
PREV_API=$(gcloud run services describe todaylaw-api --region $REGION --format 'value(status.latestReadyRevisionName)')
cat <<EOF
버전        $TAG
마이그레이션 $(yn $DO_MIGRATE)
API 배포    $(yn $DO_API)   (지금 $PREV_API)
웹 배포     $(yn $DO_WEB)   (지금 $PREV_WEB)
시크릿 교체 $(yn $ROTATE)
배치 실행   $(yn $RUN_BATCH)
태그·릴리스 $(yn $RELEASE)
EOF
[ "$DO_API" = 0 ] && [ "$DO_WEB" = 0 ] && [ "$DO_MIGRATE" = 0 ] && echo "(배포할 것 없음 — 머지·태그만)"
[ "$DRY" = 1 ] && { echo; echo "--dry-run: 여기서 멈춤"; exit 0; }
read -r -p "진행할까요? [y/N] " ok; [ "$ok" = y ] || [ "$ok" = Y ] || { echo "취소"; exit 1; }

# ── 1. 머지 ───────────────────────────────────────────────────
step "1. 릴리스 PR #$PR 머지 (dev → main)"
if [ "$(gh pr view "$PR" --json state --jq .state)" = OPEN ]; then gh pr merge "$PR" --merge; else echo "이미 머지됨"; fi
git checkout -q main && git pull -q --ff-only && echo "main: $(git log --oneline -1)"

# ── 2. 마이그레이션 ───────────────────────────────────────────
if [ "$DO_MIGRATE" = 1 ]; then
  step "2. 운영 DB 마이그레이션"
  (cd api && DATABASE_URL="$(secret DATABASE_SESSION_URL)" uv run alembic upgrade head 2>&1 | tail -2)
fi

# ── 3. 시크릿 교체 ────────────────────────────────────────────
if [ "$ROTATE" = 1 ]; then
  step "3. 재검증 시크릿 교체 (배치 Job 반영, 웹은 5단계에서)"
  bash infra/rotate-revalidate.sh
fi

# ── 4. API ────────────────────────────────────────────────────
if [ "$DO_API" = 1 ]; then
  IMG_API=$REG/api:$TAG
  step "4. API 이미지 빌드 (1~5분) — $IMG_API"
  gcloud builds submit api --tag "$IMG_API" --quiet 2>&1 | tail -2
  echo "서비스 todaylaw-api 배포"
  gcloud run deploy todaylaw-api --region $REGION --image "$IMG_API" \
    --env-vars-file "$C/api.env.yaml" --set-secrets "$(secrets_of api)" --quiet 2>&1 | tail -2
  echo "배치 Job 같은 이미지로"
  gcloud run jobs update todaylaw-batch --region $REGION --image "$IMG_API" \
    --env-vars-file "$C/job.env.yaml" --set-secrets "$(secrets_of job)" --quiet 2>&1 | tail -1
fi

# ── 5. 웹 ─────────────────────────────────────────────────────
if [ "$DO_WEB" = 1 ]; then
  IMG_WEB=$REG/web:$TAG
  step "5. 웹 이미지 빌드 (3~6분) — $IMG_WEB"
  SUBS="_IMAGE=$IMG_WEB"
  while IFS='=' read -r k v; do
    [[ -z "$k" || "$k" == \#* ]] && continue
    SUBS="$SUBS,_$k=$v"
  done < "$C/web.build-args"
  LOG=$(mktemp -t web-build)
  gcloud builds submit web --config "$C/web.cloudbuild.yaml" --substitutions "$SUBS" --quiet > "$LOG" 2>&1 \
    || { tail -25 "$LOG"; echo "❌ 빌드 실패 — 전체 로그: $LOG"; exit 1; }
  grep -E "SUCCESS|STATUS" "$LOG" | tail -1
  echo "서비스 todaylaw-web 배포"
  gcloud run deploy todaylaw-web --region $REGION --image "$IMG_WEB" \
    --platform managed --allow-unauthenticated --port 8080 \
    --memory 512Mi --cpu 1 --min-instances 0 --max-instances 3 --concurrency 80 --timeout 60 \
    --clear-env-vars --set-secrets "$(secrets_of web)" --quiet 2>&1 | tail -2
fi

# ── 6. 확인 ───────────────────────────────────────────────────
step "6. 확인 ($SITE)"
FAIL=0
check() { # 이름 기대값 실제값
  if [ "$2" = "$3" ]; then printf "  ✅ %-34s %s\n" "$1" "$3"; else printf "  ❌ %-34s %s (기대 %s)\n" "$1" "$3" "$2"; FAIL=1; fi
}
code() { curl -s -o /dev/null -w '%{http_code}' --max-time 30 "$@"; }
# 홈은 기본이 '시행' 탭이라 의안 링크가 없다 → 발의 목록에서 찾는다.
# 못 찾아도 pipefail 로 조용히 죽지 않게 || true (아래에서 '못 찾음'으로 실패 처리)
BILL=$(curl -s --max-time 30 "$SITE/bills" | grep -oE 'href="/bill/[^"]+"' | head -1 | sed -E 's#href="/bill/([^"]+)"#\1#' || true)
check "홈 /"                     200 "$(code "$SITE/")"
check "www → 308"                308 "$(code -I "https://www.todaylaw.site/")"
check "API /api/laws/shortcuts"  200 "$(code "$API_URL/api/laws/shortcuts")"
if [ -n "$BILL" ]; then
  check "의안 상세"                200 "$(code "$SITE/bill/$BILL")"
  check "OG 이미지"                200 "$(code "$SITE/api/og?type=bill&id=$BILL")"
  check "요약 1장(텔레그램) 이미지" 200 "$(code "$SITE/api/capture?type=bill&id=$BILL")"
else
  echo "  ❌ 발의 목록(/bills)에서 의안 링크를 못 찾음"; FAIL=1
fi
REVAL=$(curl -s --max-time 30 -X POST -H "x-revalidate-secret: $(secret REVALIDATE_SECRET)" "$SITE/api/revalidate" | jq -r .revalidated 2>/dev/null || echo "?")
check "재검증 (배치와 같은 시크릿)"   true "$REVAL"

# ── 7. 배치 ───────────────────────────────────────────────────
if [ "$RUN_BATCH" = 1 ]; then
  step "7. 배치 즉시 실행 (all, 10~30분 — 끝날 때까지 기다림)"
  gcloud run jobs execute todaylaw-batch --region $REGION --wait --args="-m,app.ingest.run,--job,all" 2>&1 | tail -3
fi

if [ "$FAIL" = 1 ]; then
  echo; echo "❌ 확인 실패 — 태그·릴리스는 만들지 않음. 되돌리기:"
  [ "$DO_WEB" = 1 ] && echo "  gcloud run services update-traffic todaylaw-web --region $REGION --to-revisions $PREV_WEB=100"
  [ "$DO_API" = 1 ] && echo "  gcloud run services update-traffic todaylaw-api --region $REGION --to-revisions $PREV_API=100"
  exit 1
fi

# ── 8. 태그 · GitHub Release ─────────────────────────────────
if [ "$RELEASE" = 1 ]; then
  step "8. 태그 $TAG · GitHub Release"
  git tag -a "$TAG" -m "$TAG — $TITLE"
  git push -q origin "$TAG"
  gh release create "$TAG" --verify-tag --title "$TAG — ${TITLE#*— }" --generate-notes --latest | tail -1
fi

git checkout -q dev && git pull -q --ff-only
echo
echo "✅ $TAG 끝."
echo "   이전 리비전 (되돌릴 때): web $PREV_WEB · api $PREV_API"
