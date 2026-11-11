import { requireProdEnv } from "@/lib/env";

/** 절대 주소가 필요한 곳(sitemap · robots · JSON-LD)에서 쓰는 사이트 주소. */
export const SITE_URL = requireProdEnv(
  "NEXT_PUBLIC_SITE_URL",
  process.env.NEXT_PUBLIC_SITE_URL, // 리터럴 참조여야 브라우저 번들에 인라인된다
  "http://localhost:3000",
).replace(/\/$/, "");

/** <script type="application/ld+json"> 에 넣을 문자열. `</script>` 탈출을 막는다. */
export function jsonLd(data: Record<string, unknown>): string {
  return JSON.stringify(data).replace(/</g, "\\u003c");
}
