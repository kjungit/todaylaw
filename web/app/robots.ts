import type { MetadataRoute } from "next";

import { SITE_URL } from "@/lib/site";

export default function robots(): MetadataRoute.Robots {
  return {
    rules: {
      userAgent: "*",
      allow: "/",
      // 개인 설정 화면·내부 엔드포인트는 색인할 내용이 없다.
      // /api/og 는 막지 않는다 — X·페이스북 크롤러가 robots 를 따르므로 막으면 공유 카드 이미지가 안 뜬다.
      disallow: ["/api/revalidate", "/api/card", "/api/capture", "/login", "/keywords", "/law/*/card", "/bill/*/card"],
    },
    sitemap: `${SITE_URL}/sitemap.xml`,
  };
}
