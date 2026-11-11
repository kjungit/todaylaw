import { ImageResponse } from "next/og";

import { renderCard } from "@/lib/cards";
import { cacheHeaders, loadFonts, loadShareModel } from "@/lib/share-image";

export const runtime = "nodejs";

/**
 * 예전 주소 — 텔레그램 채널 게시가 쓴다. 요약 1장(/api/card?n=summary)과 같은 이미지.
 *   GET /api/capture?type=law&id=901766 → 1080×1350 PNG
 */
export async function GET(request: Request) {
  const params = new URL(request.url).searchParams;
  const model = await loadShareModel(params.get("type") ?? "", params.get("id") ?? "", params.get("on"));
  if (!model) return new Response("not found", { status: 404 });
  return new ImageResponse(renderCard(model, "summary"), {
    width: 1080,
    height: 1350,
    fonts: await loadFonts(),
    headers: cacheHeaders(),
  });
}
