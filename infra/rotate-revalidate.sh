#!/bin/bash
# 재검증 시크릿 교체 — Secret Manager 에 새 버전을 넣고 배치 Job 에 반영한다. 값은 화면에 찍지 않는다.
#   bash infra/rotate-revalidate.sh     (보통은 release.sh --rotate-secret 이 부른다)
# 웹은 이어지는 웹 배포(새 리비전)에서 새 값을 읽는다. 그 사이 몇 분간 배치 재검증이 401 일 수 있다.
set -euo pipefail
openssl rand -hex 32 | tr -d '\n' | gcloud secrets versions add REVALIDATE_SECRET --data-file=- --quiet >/dev/null
echo "새 버전: $(gcloud secrets versions list REVALIDATE_SECRET --limit 1 --format='value(name)')"
# 비밀은 실행이 시작될 때 읽는다 — 라벨을 바꿔 새 설정으로 만든다
gcloud run jobs update todaylaw-batch --region asia-northeast3 \
  --update-labels "secret-rotated=$(date +%Y%m%d%H%M)" --quiet 2>&1 | tail -1
echo "✅ 끝. 웹은 웹 배포 단계에서 반영된다."
