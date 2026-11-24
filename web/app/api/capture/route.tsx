import { cardPng, imageResponse } from "@/lib/card-image";
import { loadShareModel } from "@/lib/share-image";

export const runtime = "nodejs";

/**
 * 요약 1장 이미지 — 텔레그램·스레드·인스타그램 자동 게시가 URL 로 가져간다 (/api/card?n=summary 와 같은 그림).
 *   GET /api/capture?type=law&id=901766            → 1080×1350 PNG
 *   GET /api/capture?type=law&id=901766&on=2026-12-01   현행이 아닌 그날 버전
 *   GET /api/capture?type=law&id=901766&format=jpg → JPEG (인스타그램은 JPEG 만 받는다)
 *   &thumb=1 → 관리자 목록 썸네일. 같은 그림이지만 SNS·공유 요청보다 뒤로 밀린다
 */
export async function GET(request: Request) {
  const params = new URL(request.url).searchParams;
  const model = await loadShareModel(params.get("type") ?? "", params.get("id") ?? "", params.get("on"));
  if (!model) return new Response("not found", { status: 404 });
  const png = await cardPng(model, "summary", request, params.has("thumb"));
  if (!png || params.get("format") !== "jpg") return imageResponse(png);

  const sharp = (await import("sharp")).default;
  const jpeg = await sharp(png).jpeg({ quality: 90, chromaSubsampling: "4:4:4" }).toBuffer();
  return imageResponse(new Uint8Array(jpeg), "image/jpeg");
}
