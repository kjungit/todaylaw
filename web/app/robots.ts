import type { MetadataRoute } from "next";

import { SITE_URL } from "@/lib/site";

export default function robots(): MetadataRoute.Robots {
  return {
    rules: {
      userAgent: "*",
      allow: "/",
      // 이미지 생성·개인 설정 화면은 색인할 내용이 없다
      disallow: ["/api/", "/login", "/keywords", "/law/*/card"],
    },
    sitemap: `${SITE_URL}/sitemap.xml`,
  };
}
