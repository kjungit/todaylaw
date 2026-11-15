import { ImageResponse } from "next/og";

import { Brand } from "@/lib/cards";
import { C, FONT, SITE_DOMAIN, loadFonts, loadLogo } from "@/lib/share-image";

export const runtime = "nodejs"; // 폰트 파일을 fs 로 읽는다

export const alt = "오늘의 법 — 오늘부터 바뀌는 법을 쉬운 말로";
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

/**
 * 사이트 기본 OG 이미지 — 법령·의안 상세는 /api/og 가 항목별 카드를 만들고,
 * 그 밖의 모든 페이지(홈·날짜·부처·검색…)는 이 공통 카드가 붙는다.
 */
export default async function OgImage() {
  const [fonts, logo] = await Promise.all([loadFonts(), loadLogo()]);
  return new ImageResponse(
    (
      <div
        style={{
          width: "100%",
          height: "100%",
          display: "flex",
          flexDirection: "column",
          justifyContent: "center",
          gap: 30,
          padding: 96,
          background: C.bg,
          color: C.text,
          fontFamily: FONT,
        }}
      >
        <Brand logo={logo} height={84} />
        <div
          style={{
            display: "flex",
            flexDirection: "column",
            fontSize: 76,
            fontWeight: 700,
            lineHeight: 1.25,
            letterSpacing: "-0.03em",
          }}
        >
          <div>오늘부터 바뀌는 법을</div>
          <div>쉬운 말로 알려드려요</div>
        </div>
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            marginTop: 24,
            paddingTop: 36,
            borderTop: `2px solid ${C.line}`,
          }}
        >
          <div style={{ fontSize: 28, color: C.sub }}>오늘 시행되는 법 · 발의된 법안 · AI 쉬운 해설</div>
          <div style={{ fontSize: 30, fontWeight: 700, color: C.accent }}>{SITE_DOMAIN}</div>
        </div>
      </div>
    ),
    { ...size, fonts },
  );
}
