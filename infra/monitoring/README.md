# monitoring — GCP 알림 구성

`setup.sh` 가 아래를 만든다. 알림은 웹훅 채널 → `infra/alert-relay` Worker → 관리자 텔레그램 DM.
배치 결과 보고(배치가 직접 보내는 텔레그램, `api/app/notify/ops.py`)와 같은 곳으로 온다.

| 종류 | 이름 | 무엇을 잡나 |
|---|---|---|
| 업타임 체크 | `todaylaw-site` | `https://todaylaw.site/` 2xx (Cloudflare Worker 를 거친 실제 경로). 5분마다, 아시아·미국 오리건·유럽 |
| 업타임 체크 | `todaylaw-api-sync` | API `/api/health/sync` 2xx + 본문에 `"stale":false` (수집·요약이 36시간 넘게 한 번도 성공 못 하면 실패) |
| 알림 정책 | 사이트·API 접속 실패 | 위 체크가 2개 이상 지역에서 실패 |
| 알림 정책 | 웹·API 5xx 급증 | Cloud Run 서비스별 5분간 5xx 5건 초과 |
| 알림 정책 | 배치 실행 실패 | `todaylaw-batch` 실행이 실패로 끝남 — 메모리·시간 초과로 강제 종료돼 배치 보고가 못 나간 경우도 잡는다 |
| 알림 정책 | 스케줄러 실행 오류 | Cloud Scheduler(06:00·08:00)가 배치를 못 띄움 (ERROR 로그) |

API 헬스 체크를 `/healthz` 가 아닌 `/api/health/sync` 로 하는 이유: Cloud Run 앞단이 `/healthz` 를 가로채 404 를 준다.

배치가 실패하면 텔레그램이 두 번 온다 — 배치 자신의 보고(잡별 상세)와 이 알림. 배치 보고 없이 이 알림만 오면 강제 종료다.

## 실행

```
bash infra/monitoring/setup.sh            # 없는 것만 만든다 (이름으로 판단)
bash infra/monitoring/setup.sh --update   # JSON 을 고친 뒤 기존 정책·체크에 반영
```

필요: `gcloud` 로그인(프로젝트 todaylaw), `~/todaylaw-prod/alert-relay-password.txt`.
지울 때는 콘솔 → Monitoring → Alerting / Uptime checks.

## 비용

- 알림 정책: 조건 1개당 월 $0.10 → 4개 $0.40/월 (+ 조회량 요금, 이 규모면 거의 0)
- 업타임 체크: 2개 × 3지역 × 5분 ≈ 월 5만 회 → 무료 범위(월 100만 회)
- 웹훅 채널, alert-relay Worker, Workers Logs: 무료

## 로그는 어디에

| 무엇 | 어디 | 보관 |
|---|---|---|
| 웹·API·배치 | Cloud Logging (`_Default` 버킷) | 30일 |
| Cloudflare Worker (edge-proxy, alert-relay) | Cloudflare 대시보드 → Workers → Logs (`[observability]`) | 3일 |
| 이용 통계 | GA4 `G-YDQ56S9ZB3` | 14개월 |
