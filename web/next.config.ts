import type { NextConfig } from "next";

const config: NextConfig = {
  // 데이터가 하루 1~2회만 바뀌므로 ISR 캐시 적중률이 매우 높다.
  // 개별 페이지에서 `export const revalidate = 3600` 으로 재검증 주기를 건다.
  reactStrictMode: true,
  // Cloud Run(Docker) 배포용 — .next/standalone 에 서버와 추적된 파일만 모은다. Vercel 에서도 무해하다.
  output: "standalone",
  // 공유 이미지(/api/og · card · capture, /icon)가 Pretendard OTF 를 경로 문자열로 읽는다.
  // 템플릿 문자열 경로는 파일 추적에 안 잡히므로 배포 번들(standalone·Vercel)에 명시적으로 넣는다.
  outputFileTracingIncludes: {
    "/**": ["./assets/fonts/**"],
  },
  // 이 크롤러들에는 조각으로 흘리지 않고 완성된 HTML(제목·설명이 head 안)을 준다.
  // 앞부분은 Next 기본 목록이고(설정하면 덮어쓴다), 뒤는 자바스크립트를 안 돌리는 AI 검색 · 다음 봇.
  htmlLimitedBots: new RegExp(
    [
      "[\\w-]+-Google|Google-[\\w-]+|Chrome-Lighthouse|Slurp|DuckDuckBot|baiduspider|yandex|sogou|bitlybot|tumblr",
      "vkShare|quora link preview|redditbot|ia_archiver|Bingbot|BingPreview|applebot|facebookexternalhit",
      "facebookcatalog|Twitterbot|LinkedInBot|Slackbot|Discordbot|WhatsApp|SkypeUriPreview|Yeti|googleweblight",
      "Googlebot|GPTBot|OAI-SearchBot|ChatGPT-User|ClaudeBot|Claude-User|Claude-SearchBot|PerplexityBot",
      "Perplexity-User|meta-externalagent|Daum",
    ].join("|"),
    "i",
  ),
  async headers() {
    return [
      { source: "/api/capture", headers: [{ key: "X-Robots-Tag", value: "noindex" }] },
      {
        source: "/:path*",
        headers: [
          { key: "Strict-Transport-Security", value: "max-age=63072000; includeSubDomains" },
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "X-Frame-Options", value: "SAMEORIGIN" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
        ],
      },
    ];
  },
};

export default config;
