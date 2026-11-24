/**
 * todaylaw.site → Cloud Run(todaylaw-web) 프록시. (.docs/11 "웹 Cloud Run 이전" 4단계)
 *
 * 서울 리전 Cloud Run 은 커스텀 도메인 연결을 지원하지 않고, Cloudflare 무료 플랜은 Host 헤더
 * 덮어쓰기를 막는다. 그래서 Worker 가 요청을 받아 run.app 주소로 다시 보낸다.
 *   · www · http → https 루트 도메인 308
 *   · 접속자 IP 를 X-Forwarded-For 로, 원래 호스트를 X-Forwarded-Host 로 전달
 *   · Next 가 돌려주는 리다이렉트(Location)에 run.app 호스트가 섞이면 todaylaw.site 로 바꾼다
 *   · 그 밖의 응답(본문·캐시 헤더·스트리밍)은 그대로 통과
 * 배포: infra/edge-proxy/README.md
 */
const ORIGIN = "https://todaylaw-web-264984267856.asia-northeast3.run.app";
const SITE_HOST = "todaylaw.site";

export default {
  async fetch(request) {
    const url = new URL(request.url);

    if (url.hostname === `www.${SITE_HOST}` || url.protocol === "http:") {
      url.hostname = SITE_HOST;
      url.protocol = "https:";
      return Response.redirect(url.toString(), 308);
    }

    const target = new URL(url.pathname + url.search, ORIGIN);
    const headers = new Headers(request.headers);
    headers.set("X-Forwarded-Host", url.hostname);
    headers.set("X-Forwarded-Proto", "https");
    const ip = request.headers.get("cf-connecting-ip");
    if (ip) headers.set("X-Forwarded-For", ip);

    const upstream = await fetch(target, {
      method: request.method,
      headers,
      body: request.method === "GET" || request.method === "HEAD" ? undefined : request.body,
      redirect: "manual",
    });

    const location = upstream.headers.get("location");
    if (!location || !location.startsWith(ORIGIN)) return upstream;

    const fixed = new Headers(upstream.headers);
    fixed.set("location", `https://${SITE_HOST}${location.slice(ORIGIN.length)}`);
    return new Response(upstream.body, { status: upstream.status, statusText: upstream.statusText, headers: fixed });
  },
};
