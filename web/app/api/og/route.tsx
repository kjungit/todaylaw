import { ImageResponse } from "next/og";

import {
  LIGHT,
  cacheHeaders,
  clamp,
  loadFonts,
  loadShareModel,
  titleSize,
} from "@/lib/share-image";

export const runtime = "nodejs"; // 폰트 파일을 fs 로 읽는다

/**
 * OG 카드 — 링크에 자동 첨부되는 미리보기 (docs/07 2절).
 *
 *   GET /api/og?type=law&id=901766                 1200×630 (페이스북 · X · 슬랙 …)
 *   GET /api/og?type=law&id=901766&variant=kakao   800×400  (카카오 SDK 공유용, 한 줄 설명 제거)
 *
 * 링크를 안 눌러도 핵심이 전달되어야 한다. 텍스트는 중앙 80% 안전 영역 안에만 둔다.
 */
export async function GET(request: Request) {
  const params = new URL(request.url).searchParams;
  const kakao = params.get("variant") === "kakao";
  const model = await loadShareModel(params.get("type") ?? "", params.get("id") ?? "");
  if (!model) return new Response("not found", { status: 404 });

  const [width, height] = kakao ? [800, 400] : [1200, 630];
  const title = titleSize(model.title, kakao ? 56 : 72, kakao ? 48 : 60);

  return new ImageResponse(
    (
      <div
        style={{
          width: "100%",
          height: "100%",
          display: "flex",
          flexDirection: "column",
          background: LIGHT.brandSoft,
          color: LIGHT.text,
          fontFamily: "Pretendard",
          borderTop: `4px solid ${LIGHT.brand}`,
          padding: kakao ? "36px 48px" : "50px 60px",
        }}
      >
        <div style={{ display: "flex", justifyContent: "space-between", fontSize: kakao ? 22 : 28 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 10, color: model.status.color, fontWeight: 600 }}>
            <div style={{ width: 12, height: 12, borderRadius: 6, background: model.status.color }} />
            {model.status.label}
          </div>
          <div style={{ color: LIGHT.muted, fontWeight: 400 }}>{model.date}</div>
        </div>

        <div style={{ ...clamp(2), marginTop: kakao ? 24 : 36, fontSize: title, fontWeight: 700, lineHeight: 1.2 }}>
          {model.title}
        </div>

        {!kakao && model.oneLiner && (
          <div style={{ ...clamp(2), marginTop: 20, fontSize: 32, color: LIGHT.muted, lineHeight: 1.4 }}>
            {model.oneLiner}
          </div>
        )}

        <div
          style={{
            marginTop: "auto",
            paddingTop: kakao ? 18 : 24,
            borderTop: `1px solid ${LIGHT.border}`,
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            fontSize: kakao ? 20 : 26,
          }}
        >
          <div style={{ ...clamp(1), color: LIGHT.muted, fontWeight: 600, maxWidth: "75%" }}>{model.meta}</div>
          <div style={{ color: LIGHT.brand, fontWeight: 700 }}>오늘의 법</div>
        </div>
      </div>
    ),
    { width, height, fonts: await loadFonts(), headers: cacheHeaders() },
  );
}
