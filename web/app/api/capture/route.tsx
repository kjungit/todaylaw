import { ImageResponse } from "next/og";

import {
  LIGHT,
  SITE_DOMAIN,
  cacheHeaders,
  clamp,
  glue,
  loadFonts,
  loadShareModel,
  titleSize,
} from "@/lib/share-image";

export const runtime = "nodejs"; // 폰트 파일을 fs 로 읽는다

/**
 * 캡처 이미지 — 내용 자체를 전달하는 공유용 (docs/07 10절).
 *
 *   GET /api/capture?type=law&id=001766   → 1080×1350 (4:5) PNG
 *
 * OG 카드와 목적이 다르다: 링크 없이 이미지만 돌아다녀도 "이게 바뀐다"가 전달되어야 한다.
 * 비교표가 있으면 비교표를, 없으면(신구법 데이터 없음·신규 제정) 그 자리에 AI 해설 앞부분을 넣는다.
 * 좋아요 수·QR·발의자 명단은 넣지 않는다. 출처 추적을 위해 하단 도메인 표기는 필수.
 */
export async function GET(request: Request) {
  const params = new URL(request.url).searchParams;
  const model = await loadShareModel(params.get("type") ?? "", params.get("id") ?? "");
  if (!model) return new Response("not found", { status: 404 });

  return new ImageResponse(
    (
      <div
        style={{
          width: "100%",
          height: "100%",
          display: "flex",
          flexDirection: "column",
          background: LIGHT.bg,
          color: LIGHT.text,
          fontFamily: "Pretendard",
          borderTop: `6px solid ${LIGHT.brand}`,
          padding: "80px 80px 72px",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 14, fontSize: 40, fontWeight: 600, color: model.status.color }}>
          <div style={{ width: 16, height: 16, borderRadius: 8, background: model.status.color }} />
          {model.status.label}
        </div>
        <div style={{ marginTop: 12, fontSize: 36, color: LIGHT.muted }}>{model.date}</div>

        <div style={{ ...clamp(2), marginTop: 48, fontSize: titleSize(model.title, 84, 72), fontWeight: 700, lineHeight: 1.2 }}>
          {model.title}
        </div>
        {model.oneLiner && (
          <div style={{ ...clamp(2), marginTop: 28, fontSize: 40, lineHeight: 1.45 }}>{model.oneLiner}</div>
        )}

        {model.diff ? <DiffBox {...model.diff} /> : <Excerpt text={model.fallbackText} />}

        <div style={{ marginTop: "auto", display: "flex", flexDirection: "column", gap: 20 }}>
          <div style={{ height: 1, background: LIGHT.border }} />
          <div style={{ ...clamp(1), fontSize: 32, color: LIGHT.muted }}>{model.meta}</div>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline" }}>
            <div style={{ display: "flex", alignItems: "center", gap: 16, fontSize: 32, fontWeight: 700, color: LIGHT.brand }}>
              <span>오늘의 법</span>
              <div style={{ width: 2, height: 30, background: LIGHT.border }} />
              <span>{SITE_DOMAIN}</span>
            </div>
            {/* 면책 전문은 레이아웃을 망친다 — 한 줄로 축약 */}
            {model.hasAI && <div style={{ fontSize: 24, color: LIGHT.muted }}>AI 요약 포함</div>}
          </div>
        </div>
      </div>
    ),
    { width: 1080, height: 1350, fonts: await loadFonts(), headers: cacheHeaders() },
  );
}

function DiffBox({ label, before, after }: { label: string; before: string | null; after: string | null }) {
  return (
    <div style={{ marginTop: 56, display: "flex", flexDirection: "column", background: LIGHT.sunken, borderRadius: 20, padding: 36, gap: 24 }}>
      <div style={{ fontSize: 28, color: LIGHT.muted, fontWeight: 600 }}>{label}</div>
      <div style={{ display: "flex", gap: 32 }}>
        <Cell label="전" text={before ?? "신설 — 기존 조문 없음"} muted />
        <div style={{ width: 2, background: LIGHT.border }} />
        <Cell label="후" text={after ?? "삭제됨"} />
      </div>
    </div>
  );
}

function Cell({ label, text, muted = false }: { label: string; text: string; muted?: boolean }) {
  return (
    <div style={{ flex: 1, display: "flex", flexDirection: "column", gap: 14 }}>
      <div style={{ fontSize: 28, color: LIGHT.muted, fontWeight: 600 }}>{label}</div>
      <div style={{ ...clamp(3), fontSize: 34, lineHeight: 1.45, color: muted ? LIGHT.muted : LIGHT.text }}>{glue(text)}</div>
    </div>
  );
}

function Excerpt({ text }: { text: string | null }) {
  if (!text) return null;
  return (
    <div style={{ ...clamp(3), marginTop: 56, fontSize: 34, lineHeight: 1.5, color: LIGHT.muted }}>
      {glue(text.replace(/\s+/g, " "))}
    </div>
  );
}
