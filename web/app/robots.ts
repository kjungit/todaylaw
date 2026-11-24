import type { MetadataRoute } from "next";

import { SITE_URL } from "@/lib/site";

export default function robots(): MetadataRoute.Robots {
  return {
    rules: {
      userAgent: "*",
      allow: "/",
      // 개인 설정 화면·내부 엔드포인트는 색인할 내용이 없다.
      // /api/og 는 막지 않는다 — X·페이스북 크롤러가 robots 를 따르므로 막으면 공유 카드 이미지가 안 뜬다.
      // /login · /keywords 는 noindex 로 뺀다 — 여기서 막으면 크롤러가 noindex 를 못 읽는다.
      // /api/capture 는 SNS 게시 때 Meta 가 가져가는 이미지라 막지 않고 X-Robots-Tag 로 색인만 뺀다(next.config).
      disallow: ["/api/revalidate", "/api/card", "/law/*/card", "/bill/*/card"],
    },
    sitemap: `${SITE_URL}/sitemap.xml`,
  };
}
