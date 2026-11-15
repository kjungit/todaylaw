# edge-proxy — todaylaw.site → Cloud Run

웹(Next.js)은 Cloud Run 서비스 `todaylaw-web`(서울)에 있다. 서울 리전은 Cloud Run 도메인 연결을
지원하지 않아서, Cloudflare Worker 가 `todaylaw.site` 요청을 `*.run.app` 으로 넘긴다.

- `worker.js` — 프록시 본체. www → 루트 308, 접속자 IP 전달, 리다이렉트 Location 의 run.app 호스트 교정
- `wrangler.toml` — Worker 이름 `todaylaw-edge`. 도메인 연결은 `routes` 주석 해제

## 배포

```
cd infra/edge-proxy
npx wrangler login          # 한 번
npx wrangler deploy         # workers.dev 주소로 올라간다 (예: https://todaylaw-edge.<계정>.workers.dev)
```

## 도메인 전환 (한 번)

1. Cloudflare DNS 에서 `todaylaw.site`·`www` 의 Vercel CNAME 삭제
2. `wrangler.toml` 의 `routes` 주석 해제 → `npx wrangler deploy` (DNS 레코드가 자동 생성된다)
3. 되돌리기: `routes` 다시 주석 → deploy, Vercel CNAME 복구

## 한도

Workers 무료는 하루 10만 요청. 페이지 한 번에 정적 파일까지 15~20 요청이 Worker 를 거치므로
하루 5천 페이지뷰 정도가 상한이다. 넘기면 Workers Paid(월 5달러) 또는 도쿄 리전 도메인 연결로 옮긴다.
