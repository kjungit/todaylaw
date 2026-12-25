/**
 * 공유 이미지 공통 — OG 카드(1200×630 / 카카오 800×400)와 카드뉴스·요약 이미지(1080×1350).
 *
 * 디자인 캔버스의 OgLaw · OgBill · CardNews1~4 · CardSummary 보드를 따른다.
 * · 라이트 고정. 카톡·트위터 배경이 제각각이라 다크 버전은 만들지 않는다.
 * · 한글 폰트를 **명시적으로** 로드한다 — @vercel/og(next/og) 의 가장 흔한 함정이다.
 *   Satori 는 woff2 를 못 읽으므로 assets/fonts 의 OTF 를 쓴다.
 * · 법령명은 keep-all. 안 하면 단어 중간에서 잘린다.
 */
import { readFile } from "node:fs/promises";
import path from "node:path";

import { api } from "@/lib/api";
import { progressNow } from "@/lib/bill-progress";
import { formatDot, isIsoDate, parseDate } from "@/lib/format";
import type { BillDetail, LawDetail } from "@/lib/types";
import { wordDiff } from "@/lib/word-diff";

export const C = {
  bg: "#FFFFFF",
  text: "#0F1419",
  sub: "#536471",
  line: "#EFF3F4",
  panel: "#F7F9F9",
  accent: "#1D6FE8",
  accentSoft: "#EDF3FD",
  onAccent: "#FFFFFF",
  /** 화면의 border-point/70 · border-red-500/70 · text-red-600 과 같은 값 */
  accentLine: "rgba(29,111,232,0.7)",
  warn: "#DC2626",
  warnLine: "rgba(239,68,68,0.7)",
};

export const SITE_DOMAIN = process.env.NEXT_PUBLIC_SITE_DOMAIN ?? "todaylaw.site";
export const FONT = "Pretendard";

type Font = { name: string; data: Buffer; weight: 400 | 500 | 600 | 700; style: "normal" };

let fontsPromise: Promise<Font[]> | null = null;

export function loadFonts(): Promise<Font[]> {
  // 실패한 Promise 를 그대로 들고 있으면 그 인스턴스의 공유 이미지가 전부 영구히 실패한다 — 다음 요청이 다시 시도하게 비운다
  fontsPromise ??= loadFontFiles().catch((e: unknown) => {
    fontsPromise = null;
    throw e;
  });
  return fontsPromise;
}

function loadFontFiles(): Promise<Font[]> {
  return Promise.all(
    (
      [
        ["Regular", 400],
        ["SemiBold", 600],
        ["Bold", 700],
      ] as const
    ).map(async ([file, weight]) => ({
      name: FONT,
      data: await readFile(path.join(process.cwd(), "assets/fonts", `Pretendard-${file}.otf`)),
      weight,
      style: "normal" as const,
    })),
  );
}

/** 로고 원본(public/images/logo-light.png) 의 가로/세로 비율 — 높이만 정하면 너비가 따라온다. */
export const LOGO_RATIO = 1340 / 416;

let logoPromise: Promise<string> | null = null;

/** 공유 이미지 왼쪽 상단 로고. Satori 는 외부 URL 을 못 받으므로 data URL 로 넣는다. 배경이 항상 흰색이라 라이트 로고 고정. */
export function loadLogo(): Promise<string> {
  logoPromise ??= readFile(path.join(process.cwd(), "public/images/logo-light.png"))
    .then((buf) => `data:image/png;base64,${buf.toString("base64")}`)
    .catch((e: unknown) => {
      logoPromise = null;
      throw e;
    });
  return logoPromise;
}

/** 공유 이미지에 필요한 것만 추린 형태. 법령·의안 공통. */
export interface ShareModel {
  type: "law" | "bill";
  /** "10월 4일부터 시행" / "10월 4일 발의" */
  badge: string;
  title: string; // AI 쉬운 이름, 없으면 정식명칭
  officialName: string;
  meta: string; // 자동차관리법 · 국토교통부
  oneLiner: string | null;
  explanation: string | null; // AI 해설 (없으면 null)
  /** 살펴볼 점 — 시행되면 문제가 되거나 우려될 수 있는 점 1~2문장 (v6~, 없으면 null) */
  concerns: string | null;
  /** 바뀐 부분만 — "2년마다" → "3년마다" */
  change: { before: string | null; after: string | null } | null;
  facts: [string, string][]; // 한눈에 정리 표
  /** 법안: 발의자 · 소관위 · 진행 단계 */
  bill?: { sponsor: string; committee: string | null; stage: number; proposed: string };
  /** 법안: 본회의 표결 — 국회 기록 그대로. 표결 전이면 없다 */
  vote?: ShareVote;
}

export interface ShareVote {
  date: string | null; // 2026.12.02
  yes: number;
  no: number;
  abstain: number;
  absent: number;
  parties: { party: string; yes: number; no: number; abstain: number; absent: number }[];
  passed: boolean;
  /** 다시 표결했으면 위 숫자는 첫 표결이다 — 숫자만 보고 결과를 오해하지 않게 함께 적는다 */
  revote: { date: string; passed: boolean } | null;
}

export async function loadShareModel(
  type: string,
  id: string,
  on?: string | null,
  /** 표결을 마쳤어도 발의 소식으로 그린다 — SNS 의 "발의" 게시물은 글이 발의일이다 */
  asProposed = false,
): Promise<ShareModel | null> {
  if (!/^[\w-]{1,40}$/.test(id)) return null;
  try {
    if (type === "law") {
      // `on` = 그날 시행 버전. 없으면 현행 — 상세 화면(?on=)과 같은 버전을 그려야 시행일·바뀐 내용이 맞는다
      const version = on && isIsoDate(on) ? `&on=${on}` : "";
      const law = await api<LawDetail>(`/api/items/law/${id}?diff_limit=1${version}`); // 첫 행만 쓴다
      const { fact } = law;
      const first = law.diff?.[0] ?? null;
      return {
        type: "law",
        badge: `${monthDay(fact.effective_date)}부터 시행`,
        title: law.ai?.easy_name ?? fact.official_name,
        officialName: fact.official_name,
        // 쉬운 이름이 없으면 제목이 곧 정식명칭 — 같은 말을 두 번 쓰지 않는다
        meta: [law.ai ? fact.official_name : null, fact.dept_name?.split(",").join(", ")].filter(Boolean).join(" · "),
        oneLiner: law.ai?.one_liner ?? null,
        explanation: law.ai?.summary ?? null,
        concerns: law.ai?.concerns ?? null,
        change: first ? changedPart(first.before, first.after) : null,
        facts: [
          ["법령", fact.official_name],
          ["구분", [fact.law_type, fact.revision_type].filter(Boolean).join(" · ") || "—"],
          ["소관", fact.dept_name?.split(",").join(", ") ?? "—"],
          ["공포", fact.promulgation_date ? formatDot(fact.promulgation_date) : "—"],
          ["시행", formatDot(fact.effective_date)],
        ],
      };
    }
    if (type === "bill") {
      const bill = await api<BillDetail>(`/api/items/bill/${id}`);
      const { fact } = bill;
      const primary = bill.proposers.find((p) => p.is_primary);
      const co = bill.proposers.length - 1;
      const sponsor = primary
        ? `${primary.member_name} 의원${co > 0 ? ` 외 ${co}인` : ""}`
        : (fact.proposer ?? "발의자 미상");
      const stage = ["passed", "rejected", "promulgated"].includes(fact.status)
        ? 2
        : fact.committee || ["in_committee", "in_legislation"].includes(fact.status)
          ? 1
          : 0;
      const vote = asProposed ? undefined : shareVote(bill);
      return {
        type: "bill",
        badge: (asProposed ? null : voteBadge(bill)) ?? `${monthDay(fact.propose_date)} 발의`,
        title: bill.ai?.easy_name ?? fact.official_name,
        officialName: fact.official_name,
        meta: [bill.ai ? fact.official_name : null, fact.committee ?? "소관위 회부 전"].filter(Boolean).join(" · "),
        oneLiner: bill.ai?.one_liner ?? null,
        explanation: bill.ai?.summary ?? null,
        concerns: bill.ai?.concerns ?? null,
        change: null,
        facts: [
          ["법안", fact.official_name],
          ["발의", `${formatDot(fact.propose_date)}${fact.bill_no ? ` · 의안번호 ${fact.bill_no}` : ""}`],
          ["발의자", sponsor],
          ["소관위", fact.committee ?? "회부 전"],
          ["진행", stage === 2 ? progressNow(bill) : BILL_STAGES[stage]],
        ],
        vote,
        bill: { sponsor, committee: fact.committee ?? null, stage, proposed: formatDot(fact.propose_date) },
      };
    }
  } catch {
    return null;
  }
  return null;
}

/** 카드 '진행' 행 — bill.stage(0 발의 · 1 위원회 심사)와 같은 눈금. 본회의까지 간 법안은 progressNow 로 적는다. */
const BILL_STAGES = ["발의 · 위원회 회부 전", "위원회 심사 중"];

function shareVote({ vote, fact, progress }: BillDetail): ShareVote | undefined {
  if (!vote) return undefined;
  const { yes, no, abstain, absent, parties } = vote;
  return {
    date: vote.vote_date ? formatDot(vote.vote_date) : null,
    yes,
    no,
    abstain,
    absent,
    parties: parties.map((p) => ({ party: p.party, yes: p.yes, no: p.no, abstain: p.abstain, absent: p.absent })),
    // 재표결까지 갔다면 첫 표결은 통과한 것이다
    passed: fact.status !== "rejected" || !!progress.revote_date,
    revote: progress.revote_date ? { date: formatDot(progress.revote_date), passed: fact.status !== "rejected" } : null,
  };
}

/** 표결이 끝난 법안의 라벨 — "12월 2일 본회의 통과" / "7월 25일 재표결 부결". */
function voteBadge({ vote, fact, progress }: BillDetail): string | null {
  const result = fact.status === "rejected" ? "부결" : "통과";
  if (progress.revote_date) return `${monthDay(progress.revote_date)} 재표결 ${result}`;
  return vote?.vote_date ? `${monthDay(vote.vote_date)} 본회의 ${result}` : null;
}

function monthDay(iso: string): string {
  const d = parseDate(iso);
  return `${d.getMonth() + 1}월 ${d.getDate()}일`;
}

/**
 * 비교표 한 행에서 바뀐 구간만 — 앞뒤 한 어절씩 붙여서.
 * 카드 2장(전후 비교)과 요약 1장의 큰 글씨 자리에 쓴다.
 */
export function changedPart(before: string | null, after: string | null) {
  const strip = (t: string | null) => t && t.replace(/^제\s*\d+\s*조(?:\s*의\s*\d+)?(?:\s*\([^)]*\))?\s*/, "");
  const a = strip(before);
  const b = strip(after);
  if (a == null || b == null) return { before: a && clip(a), after: b && clip(b) };
  const parts = wordDiff(a, b);
  const idx = parts.map((p, i) => (p.added || p.removed ? i : -1)).filter((i) => i >= 0);
  if (idx.length === 0) return { before: clip(a), after: clip(b) };
  // diff 는 연속된 같은 어절을 한 덩어리로 준다 — 앞뒤 문맥은 덩어리째가 아니라 한두 어절만 남긴다.
  const slice = parts.slice(idx[0], idx[idx.length - 1] + 1);
  const lead = idx[0] > 0 ? tail(parts[idx[0] - 1].value) : "";
  const trail = idx[idx.length - 1] + 1 < parts.length ? head(parts[idx[idx.length - 1] + 1].value) : "";
  const side = (keep: (p: { added?: boolean; removed?: boolean }) => boolean) =>
    clip(`${lead}${slice.filter(keep).map((p) => p.value).join("")}${trail}`.trim());
  return { before: side((p) => !p.added), after: side((p) => !p.removed) };
}

const CONTEXT = 12; // 바뀐 구간 앞뒤로 남길 글자 수 (어절 경계로 자른다)

function tail(text: string): string {
  if (text.length <= CONTEXT) return text;
  const cut = text.slice(-CONTEXT);
  const at = cut.search(/\s/);
  return `…${at >= 0 ? cut.slice(at + 1) : cut}`;
}

function head(text: string): string {
  if (text.length <= CONTEXT) return text;
  const cut = text.slice(0, CONTEXT);
  const at = cut.lastIndexOf(" ");
  return `${at > 0 ? cut.slice(0, at) : cut}…`;
}

function clip(text: string, max = 60): string {
  return text.length > max ? `${text.slice(0, max - 1)}…` : text;
}

/**
 * 숫자와 한글 사이에서 줄이 끊기지 않게 WORD JOINER(U+2060)를 넣는다.
 * Satori 는 keep-all 을 한글끼리만 적용해서 `2 / 년마다`, `제1 / 항` 처럼 끊긴다.
 */
export function glue(text: string): string {
  return text.replace(/(\d)(?=[가-힣])/g, "$1⁠").replace(/([가-힣])(?=\d)/g, "$1⁠");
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

/** 글자 수에 따라 크기를 줄인다 — 줄이 넘치면 카드가 무너진다. */
export function fit(text: string, steps: [number, number][]): number {
  for (const [maxLen, size] of steps) if (text.length <= maxLen) return size;
  return steps[steps.length - 1][1];
}

/** 메타 태그용 OG 이미지 경로 (metadataBase 기준 상대경로). */
export function ogImagePath(type: "law" | "bill", id: string, on?: string | null): string {
  return `/api/og?type=${type}&id=${encodeURIComponent(id)}${on ? `&on=${on}` : ""}`;
}

export function cacheHeaders(): Record<string, string> {
  // 법령 원문은 불변이지만 AI 요약은 prompt_version 이 바뀌면 재생성된다 → immutable 대신 하루.
  return { "Cache-Control": "public, max-age=3600, s-maxage=86400, stale-while-revalidate=86400" };
}
