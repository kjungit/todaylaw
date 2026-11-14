import { ImageResponse } from "next/og";

import { renderCard } from "@/lib/cards";
import { cacheHeaders, loadFonts, loadLogo, loadShareModel } from "@/lib/share-image";

export const runtime = "nodejs";

/**
 * 요약 1장 이미지 — 텔레그램·스레드·인스타그램 자동 게시가 URL 로 가져간다 (/api/card?n=summary 와 같은 그림).
 *   GET /api/capture?type=law&id=901766            → 1080×1350 PNG
 *   GET /api/capture?type=law&id=901766&on=2026-12-01   현행이 아닌 그날 버전
 *   GET /api/capture?type=law&id=901766&format=jpg → JPEG (인스타그램은 JPEG 만 받는다)
 */
export async function GET(request: Request) {
  const params = new URL(request.url).searchParams;
  const model = await loadShareModel(params.get("type") ?? "", params.get("id") ?? "", params.get("on"));
  if (!model) return new Response("not found", { status: 404 });
  const [fonts, logo] = await Promise.all([loadFonts(), loadLogo()]);
  const png = new ImageResponse(renderCard(model, "summary", logo), {
    width: 1080,
    height: 1350,
    fonts,
    headers: cacheHeaders(),
  });
  if (params.get("format") !== "jpg") return png;

  const sharp = (await import("sharp")).default;
  const jpeg = await sharp(Buffer.from(await png.arrayBuffer()))
    .jpeg({ quality: 90, chromaSubsampling: "4:4:4" })
    .toBuffer();
  return new Response(new Uint8Array(jpeg), {
    headers: { ...cacheHeaders(), "Content-Type": "image/jpeg" },
  });
}
