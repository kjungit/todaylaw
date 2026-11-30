# alert-relay — GCP 모니터링 알림 → 텔레그램

GCP Cloud Monitoring 에는 텔레그램 알림 채널이 없다. 웹훅(basic auth) 채널이 이 Worker 로 보내면
Worker 가 한국어 메시지로 바꿔 **배치 보고와 같은 관리자 텔레그램 DM** 으로 보낸다.
사이트 프록시(`infra/edge-proxy`)와는 다른 Worker(`todaylaw-alerts`) — 알림 쪽 문제가 사이트에 번지지 않게.

```
GCP 알림 정책 (infra/monitoring) ─웹훅 basic auth─▶ todaylaw-alerts.<계정>.workers.dev ─▶ 텔레그램 관리자 DM
```

- 장애: `🚨 장애 · <정책 이름>` + 설명 · 조건 · 값 · 시작 시각(KST) · GCP 링크
- 복구: `✅ 복구 · <정책 이름>` + 지속 시간
- 텔레그램 전송이 실패하면 502 → GCP 가 재시도. 실패 내용은 Workers Logs(3일)에 남는다

## 배포 (처음 한 번)

```
cd infra/alert-relay
npx wrangler deploy
# 비밀값 — 화면에 찍지 않게 파일에서 넣는다
printf %s gcp | npx wrangler secret put RELAY_USER
gcloud secrets versions access latest --secret ALERT_RELAY_PASSWORD | npx wrangler secret put RELAY_PASSWORD
gcloud secrets versions access latest --secret TELEGRAM_BOT_TOKEN   | npx wrangler secret put TELEGRAM_BOT_TOKEN
npx wrangler secret put TELEGRAM_CHAT_ID                 # job.env.yaml 의 TELEGRAM_ADMIN_CHAT_ID
```

`alert-relay-password.txt` 는 `openssl rand -hex 24` 로 만든다. GCP 채널(`infra/monitoring/setup.sh`)도 같은 파일을 읽는다.
비밀번호를 바꾸면 Worker 비밀값과 GCP 채널을 둘 다 바꿔야 한다 (채널은 콘솔에서 수정하거나 지우고 setup.sh 재실행).

## 연결 테스트

```
curl -u "gcp:$(gcloud secrets versions access latest --secret ALERT_RELAY_PASSWORD)" -H 'content-type: application/json' \
  -d '{"incident":{"state":"open","policy_name":"연결 테스트","started_at":'"$(date +%s)"'}}' \
  https://todaylaw-alerts.kjundwa.workers.dev
```

`ok` 와 함께 관리자 DM 에 메시지가 오면 정상. 인증이 없거나 틀리면 401.

## 로그

`npx wrangler tail todaylaw-alerts` (실시간) 또는 Cloudflare 대시보드 → Workers → todaylaw-alerts → Logs.
