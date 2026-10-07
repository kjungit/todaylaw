import { ImageResponse } from "next/og";

import { C, FONT, loadFonts } from "@/lib/share-image";

/** 앱 아이콘 — 포인트색 바탕에 흰 '법'. 홈 화면·탭에서 작은 크기로도 읽히게 한 글자만. */
export async function appIcon(size: number, rounded: boolean) {
  return new ImageResponse(
    (
      <div
        style={{
          width: "100%",
          height: "100%",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          background: C.accent,
          color: "#FFFFFF",
          fontFamily: FONT,
          fontWeight: 700,
          fontSize: size * 0.56,
          borderRadius: rounded ? size * 0.22 : 0,
          letterSpacing: "-0.04em",
        }}
      >
        법
      </div>
    ),
    { width: size, height: size, fonts: await loadFonts() },
  );
}
