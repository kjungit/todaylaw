import { ImageResponse } from "next/og";
import type { ReactElement } from "react";

import { renderCard, type CardKind } from "@/lib/cards";
import { ImageAborted, queuedImage } from "@/lib/image-queue";
import { cacheHeaders, loadFonts, loadLogo, type ShareModel } from "@/lib/share-image";

type Png = Uint8Array<ArrayBuffer>;

/** 공유 이미지 한 장 PNG. 줄을 서서 그린다(image-queue). 요청한 쪽이 떠났으면 null. */
export async function drawPng(
  key: string,
  draw: (logo: string) => ReactElement,
  [width, height]: [number, number],
  request: Request,
  thumb = false,
): Promise<Png | null> {
  try {
    return await queuedImage(
      key,
      async () => {
        const [fonts, logo] = await Promise.all([loadFonts(), loadLogo()]);
        return new ImageResponse(draw(logo), { width, height, fonts }).arrayBuffer();
      },
      { signal: request.signal, thumb },
    );
  } catch (e) {
    if (e instanceof ImageAborted) return null;
    throw e;
  }
}

/** 카드뉴스 · 요약 카드(1080×1350). 키에 내용을 넣어, 바뀌면(AI 요약 갱신 등) 다시 그린다. */
export function cardPng(model: ShareModel, kind: CardKind, request: Request, thumb = false): Promise<Png | null> {
  return drawPng(`card:${kind}:${JSON.stringify(model)}`, (logo) => renderCard(model, kind, logo), [1080, 1350], request, thumb);
}

/** `data` 가 null 이면 요청한 쪽이 이미 떠난 것 — 받을 사람이 없다. */
export function imageResponse(data: Png | null, type: "image/png" | "image/jpeg" = "image/png"): Response {
  if (!data) return new Response(null, { status: 499 });
  return new Response(data, { headers: { ...cacheHeaders(), "Content-Type": type } });
}
