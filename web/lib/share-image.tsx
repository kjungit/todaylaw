/**
 * 공유 이미지 공통 — OG 카드(1200×630 / 카카오 800×400)와 캡처 이미지(1080×1350).
 *
 * docs/07_공유디자인.md 2절·10절.
 * · 라이트 고정. 카톡·트위터 배경이 제각각이라 다크 버전은 만들지 않는다.
 * · 한글 폰트를 **명시적으로** 로드한다 — @vercel/og(next/og) 의 가장 흔한 함정이다.
 *   Satori 는 woff2 를 못 읽으므로 assets/fonts 의 OTF 를 쓴다.
 * · 법령명은 keep-all. 안 하면 단어 중간에서 잘린다.
 */
import { readFile } from "node:fs/promises";
import path from "node:path";

import { api } from "@/lib/api";
import { billStatusView, formatDot, lawStatusView, type StatusTone } from "@/lib/format";
import type { BillDetail, LawDetail } from "@/lib/types";

export const LIGHT = {
  bg: "#FBF9F6",
  sunken: "#F2EDE6",
  border: "#E3DACE",
  text: "#2A211B",
  muted: "#6B5D52",
  brand: "#6B4423",
  brandSoft: "#EFE4D7",
};

const TONE: Record<StatusTone, string> = {
  proposed: "#2F6F4E",
  effective: "#1F5F8B",
  upcoming: "#8A6D1F",
  discarded: "#8B3A3A",
  neutral: LIGHT.muted,
};

export const SITE_DOMAIN = process.env.NEXT_PUBLIC_SITE_DOMAIN ?? "todaylaw.kr";

type Font = { name: string; data: Buffer; weight: 400 | 600 | 700; style: "normal" };

let fontsPromise: Promise<Font[]> | null = null;

export function loadFonts(): Promise<Font[]> {
  fontsPromise ??= Promise.all(
    (
      [
        ["Regular", 400],
        ["SemiBold", 600],
        ["Bold", 700],
      ] as const
    ).map(async ([file, weight]) => ({
      name: "Pretendard",
      data: await readFile(path.join(process.cwd(), "assets/fonts", `Pretendard-${file}.otf`)),
      weight,
      style: "normal" as const,
    })),
  );
  return fontsPromise;
}

/** 공유 이미지에 필요한 것만 추린 형태. 법령·의안 공통. */
export interface ShareModel {
  status: { label: string; color: string };
  date: string; // YYYY.MM.DD
  title: string; // AI 쉬운 이름, 없으면 정식명칭
  oneLiner: string | null;
  meta: string; // 자동차관리법 · 국토교통부
  diff: { label: string; before: string | null; after: string | null } | null;
  fallbackText: string | null; // 비교표가 없을 때 그 자리에 넣을 AI 해설/개정문 앞부분
  hasAI: boolean;
}

export async function loadShareModel(type: string, id: string): Promise<ShareModel | null> {
  if (!/^[\w-]{1,40}$/.test(id)) return null;
  try {
    if (type === "law") {
      const law = await api<LawDetail>(`/api/items/law/${id}`);
      const status = lawStatusView(law.fact.effective_date, law.fact.revision_type);
      const first = law.diff?.[0] ?? null;
      return {
        status: { label: status.label, color: TONE[status.tone] },
        date: formatDot(law.fact.effective_date),
        title: law.ai?.easy_name ?? law.fact.official_name,
        oneLiner: law.ai?.one_liner ?? null,
        meta: [law.fact.official_name, law.fact.dept_name].filter(Boolean).join(" · "),
        diff: first
          ? {
              label: [first.article_label, first.article_title].filter(Boolean).join(" "),
              before: first.before && stripHead(first.before),
              after: first.after && stripHead(first.after),
            }
          : null,
        fallbackText: law.ai?.summary ?? law.raw_clauses?.[0] ?? null,
        hasAI: !!law.ai,
      };
    }
    if (type === "bill") {
      const bill = await api<BillDetail>(`/api/items/bill/${id}`);
      const status = billStatusView(bill.fact.status);
      return {
        status: { label: status.label, color: TONE[status.tone] },
        date: formatDot(bill.fact.propose_date),
        title: bill.ai?.easy_name ?? bill.fact.official_name,
        oneLiner: bill.ai?.one_liner ?? null,
        meta: [bill.fact.official_name, bill.fact.committee].filter(Boolean).join(" · "),
        diff: null,
        fallbackText: bill.ai?.summary ?? null,
        hasAI: !!bill.ai,
      };
    }
  } catch {
    return null;
  }
  return null;
}

/**
 * 조문 머리(`제43조(자동차검사) `)는 비교표 상단 라벨로 따로 보여주므로 본문에서 뗀다.
 * 좁은 칸에서 정작 바뀐 부분이 말줄임으로 잘려 나가는 것을 막는다.
 */
function stripHead(text: string): string {
  return text.replace(/^제\s*\d+\s*조(?:\s*의\s*\d+)?(?:\s*\([^)]*\))?\s*/, "");
}

/**
 * 숫자와 한글 사이에서 줄이 끊기지 않게 WORD JOINER(U+2060)를 넣는다.
 * Satori 는 keep-all 을 한글끼리만 적용해서 `2 / 년마다`, `제1 / 항` 처럼 끊긴다.
 */
export function glue(text: string): string {
  return text.replace(/(\d)(?=[가-힣])/g, "$1\u2060").replace(/([가-힣])(?=\d)/g, "$1\u2060");
}

/** 줄 수 제한 + 말줄임. Satori 는 display:block 에서 lineClamp 를 지원한다. */
export function clamp(lines: number): React.CSSProperties {
  return {
    display: "block",
    lineClamp: lines,
    overflow: "hidden",
    wordBreak: "keep-all",
  } as React.CSSProperties;
}

/** 쉬운 이름이 길면 글자를 줄인다 — 3줄이 되면 카드가 무너진다. */
export function titleSize(title: string, base: number, small: number): number {
  return title.length > 14 ? small : base;
}

/** 메타 태그용 OG 이미지 경로 (metadataBase 기준 상대경로). */
export function ogImagePath(type: "law" | "bill", id: string): string {
  return `/api/og?type=${type}&id=${encodeURIComponent(id)}`;
}

export function captureImagePath(type: "law" | "bill", id: string): string {
  return `/api/capture?type=${type}&id=${encodeURIComponent(id)}`;
}

/** `오늘의법_자동차관리법_20260921.png` */
export function captureFileName(officialName: string, isoDate: string): string {
  const safe = officialName.replace(/[\\/:*?"<>|]/g, "").replace(/\s+/g, "");
  return `오늘의법_${safe}_${isoDate.replaceAll("-", "")}.png`;
}

export function cacheHeaders(): Record<string, string> {
  // 법령 원문은 불변이지만 AI 요약은 prompt_version 이 바뀌면 재생성된다 → immutable 대신 하루.
  return { "Cache-Control": "public, max-age=3600, s-maxage=86400, stale-while-revalidate=86400" };
}
