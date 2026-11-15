import { ImageResponse } from "next/og";

import { CARD_KINDS, renderCard, type CardKind } from "@/lib/cards";
import { cacheHeaders, loadFonts, loadLogo, loadShareModel } from "@/lib/share-image";

export const runtime = "nodejs"; // 폰트 파일을 fs 로 읽는다

const KINDS: CardKind[] = ["1", "2", "3", "4", "summary"];

/**
 * 카드뉴스 · 요약 이미지 (1080×1350, 4:5).
 *
 *   GET /api/card?type=law&id=901766&n=1..4   카드뉴스 (인스타 캐러셀) — 의안은 n=1..3 (전후 비교 없음)
 *   GET /api/card?type=law&id=901766&n=summary 요약 1장 (카톡·스토리)
 *
 * 링크 없이 이미지만 돌아다녀도 "무엇이 바뀌나"가 전달되어야 한다. 하단 도메인 표기는 필수.
 */
export async function GET(request: Request) {
  const params = new URL(request.url).searchParams;
  const n = (params.get("n") ?? "summary") as CardKind;
  if (!KINDS.includes(n)) return new Response("bad n", { status: 400 });
  const model = await loadShareModel(params.get("type") ?? "", params.get("id") ?? "", params.get("on"));
  if (!model) return new Response("not found", { status: 404 });
  if (n !== "summary" && !CARD_KINDS[model.type].includes(n)) return new Response("bad n", { status: 400 });

  const [fonts, logo] = await Promise.all([loadFonts(), loadLogo()]);
  return new ImageResponse(renderCard(model, n, logo), {
    width: 1080,
    height: 1350,
    fonts,
    headers: cacheHeaders(),
  });
}
