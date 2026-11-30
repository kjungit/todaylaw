#!/bin/bash
# GCP Cloud Monitoring 알림 구성 — 업타임 체크 2개 + 알림 정책 4개 → 웹훅 채널 → Worker(todaylaw-alerts) → 텔레그램 관리자 DM.
#   bash infra/monitoring/setup.sh            없는 것만 만든다 (이름으로 판단, 다시 실행해도 안전)
#   bash infra/monitoring/setup.sh --update   이미 있는 정책·업타임 체크도 JSON 내용으로 덮어쓴다
# 필요: gcloud 로그인(프로젝트 todaylaw), Secret Manager ALERT_RELAY_PASSWORD (Worker RELAY_PASSWORD 와 같은 값)
# 비용: 알림 정책 조건 1개당 월 $0.10 (4개 → $0.40). 업타임 체크·웹훅 채널은 무료 범위.
set -euo pipefail
cd "$(dirname "$0")"
PROJECT=todaylaw
API=https://monitoring.googleapis.com/v3/projects/$PROJECT
RELAY_URL=https://todaylaw-alerts.kjundwa.workers.dev
CHANNEL_NAME="todaylaw-alerts → 텔레그램"
# 비밀번호는 Secret Manager 에서 잠깐 꺼내 쓰고 지운다
PASSWORD_FILE=$(mktemp)
trap 'rm -f "$PASSWORD_FILE"' EXIT
gcloud secrets versions access latest --secret ALERT_RELAY_PASSWORD > "$PASSWORD_FILE"
UPDATE=0; [ "${1:-}" = "--update" ] && UPDATE=1

TOKEN=$(gcloud auth print-access-token)
call() { # METHOD URL [BODY]
  local out code
  out=$(curl -s -w '\n%{http_code}' -X "$1" -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" "$2" ${3:+--data-binary "$3"})
  code=${out##*$'\n'}; out=${out%$'\n'*}
  if [ "$code" -ge 300 ]; then echo "❌ $1 $2 → $code" >&2; echo "$out" >&2; exit 1; fi
  printf '%s' "$out"
}
find_name() { # 목록 URL, 키, displayName → resource name
  call GET "$1?pageSize=200" | python3 -c "
import json,sys
d=json.load(sys.stdin)
print(next((x['name'] for x in d.get(sys.argv[1],[]) if x.get('displayName')==sys.argv[2]),''))" "$2" "$3"
}

echo "════ 1. 알림 채널 (웹훅 basic auth → $RELAY_URL)"
[ -s "$PASSWORD_FILE" ] || { echo "❌ $PASSWORD_FILE 없음"; exit 1; }
CHANNEL=$(find_name "$API/notificationChannels" notificationChannels "$CHANNEL_NAME")
if [ -z "$CHANNEL" ]; then
  BODY=$(python3 -c "
import json,sys
print(json.dumps({'type':'webhook_basicauth','displayName':sys.argv[1],
  'labels':{'url':sys.argv[2],'username':'gcp','password':open(sys.argv[3]).read().strip()}}))" "$CHANNEL_NAME" "$RELAY_URL" "$PASSWORD_FILE")
  CHANNEL=$(call POST "$API/notificationChannels" "$BODY" | python3 -c "import json,sys;print(json.load(sys.stdin)['name'])")
  echo "  만듦 $CHANNEL"
else
  echo "  있음 $CHANNEL"
fi

echo "════ 2. 업타임 체크"
for f in uptime-*.json; do
  NAME=$(python3 -c "import json,sys;print(json.load(open(sys.argv[1]))['displayName'])" "$f")
  EXIST=$(find_name "$API/uptimeCheckConfigs" uptimeCheckConfigs "$NAME")
  if [ -z "$EXIST" ]; then
    call POST "$API/uptimeCheckConfigs" "$(cat "$f")" >/dev/null; echo "  만듦 $NAME"
  elif [ "$UPDATE" = 1 ]; then
    MASK="httpCheck,period,timeout,selectedRegions,contentMatchers"
    call PATCH "https://monitoring.googleapis.com/v3/$EXIST?updateMask=$MASK" "$(cat "$f")" >/dev/null; echo "  갱신 $NAME"
  else
    echo "  있음 $NAME"
  fi
done

echo "════ 3. 알림 정책"
for f in policy-*.json; do
  BODY=$(python3 -c "
import json,sys
p=json.load(open(sys.argv[1])); p['notificationChannels']=[sys.argv[2]]; p['enabled']=True
print(json.dumps(p, ensure_ascii=False))" "$f" "$CHANNEL")
  NAME=$(python3 -c "import json,sys;print(json.loads(sys.argv[1])['displayName'])" "$BODY")
  EXIST=$(find_name "$API/alertPolicies" alertPolicies "$NAME")
  if [ -z "$EXIST" ]; then
    call POST "$API/alertPolicies" "$BODY" >/dev/null; echo "  만듦 $NAME"
  elif [ "$UPDATE" = 1 ]; then
    call PATCH "https://monitoring.googleapis.com/v3/$EXIST?updateMask=documentation,conditions,combiner,alertStrategy,notificationChannels,enabled" "$BODY" >/dev/null; echo "  갱신 $NAME"
  else
    echo "  있음 $NAME"
  fi
done

echo
echo "✅ 끝. 콘솔: https://console.cloud.google.com/monitoring/alerting?project=$PROJECT"
echo "   업타임 체크 첫 결과는 5~10분 뒤. 연결 테스트는 infra/alert-relay/README.md"
