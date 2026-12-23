import { SITE_URL } from "@/lib/site";

export const revalidate = 86400;

/** 다음 웹마스터도구 소유 확인 — robots.txt 의 주석 한 줄로 확인한다(공개값). */
const DAUM_WEBMASTER = "0ef5891013c7ae2c30e838d0a2a4bf7e660a23f68382ef306a88b407fefeb3c9:h3eFpSw+Zii7FXTJQZjnsQ==";

/**
 * robots.txt — 주석 줄(다음 소유 확인)이 필요해서 MetadataRoute.Robots 대신 직접 쓴다.
 * - 개인 설정 화면·내부 엔드포인트는 색인할 내용이 없다.
 * - /api/og 는 막지 않는다 — X·페이스북 크롤러가 robots 를 따르므로 막으면 공유 카드 이미지가 안 뜬다.
 * - /login · /keywords 는 noindex 로 뺀다 — 여기서 막으면 크롤러가 noindex 를 못 읽는다.
 * - /api/capture 는 SNS 게시 때 Meta 가 가져가는 이미지라 막지 않고 X-Robots-Tag 로 색인만 뺀다(next.config).
 */
export function GET() {
  const body = `#DaumWebMasterTool:${DAUM_WEBMASTER}
User-Agent: *
Allow: /
Disallow: /api/revalidate
Disallow: /api/card
Disallow: /law/*/card
Disallow: /bill/*/card

Sitemap: ${SITE_URL}/sitemap.xml
`;
  return new Response(body, { headers: { "Content-Type": "text/plain; charset=utf-8" } });
}
