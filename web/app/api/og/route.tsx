import { ImageResponse } from "next/og";

import { renderOg } from "@/lib/cards";
import { cacheHeaders, loadFonts, loadLogo, loadShareModel } from "@/lib/share-image";

export const runtime = "nodejs"; // 폰트 파일을 fs 로 읽는다

/**
 * OG 카드 — 링크에 자동 첨부되는 미리보기 (OgLaw / OgBill 보드).
 *
 *   GET /api/og?type=law&id=901766                 1200×630 (페이스북 · X · 슬랙 …)
 *   GET /api/og?type=law&id=901766&variant=kakao   800×400  (카카오 SDK 공유용, 오른쪽 단 제거)
 */
export async function GET(request: Request) {
  const params = new URL(request.url).searchParams;
  const kakao = params.get("variant") === "kakao";
  const model = await loadShareModel(params.get("type") ?? "", params.get("id") ?? "", params.get("on"));
  if (!model) return new Response("not found", { status: 404 });

  const [width, height] = kakao ? [800, 400] : [1200, 630];
  const [fonts, logo] = await Promise.all([loadFonts(), loadLogo()]);
  return new ImageResponse(renderOg(model, logo, kakao), {
    width,
    height,
    fonts,
    headers: cacheHeaders(),
  });
}
