import type { BillStatus } from "./types";

const WEEKDAYS = ["일", "월", "화", "수", "목", "금", "토"] as const;

export function parseDate(iso: string): Date {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(y, m - 1, d);
}

/** `2026-09-21` → `2026년 9월 21일` */
export function formatFull(iso: string): string {
  const d = parseDate(iso);
  return `${d.getFullYear()}년 ${d.getMonth() + 1}월 ${d.getDate()}일`;
}

/** `2026-09-21` → `9월 21일 (월)` */
export function formatDayHeader(iso: string): string {
  const d = parseDate(iso);
  return `${d.getMonth() + 1}월 ${d.getDate()}일 (${WEEKDAYS[d.getDay()]})`;
}

/** `2026-09-21` → `2026.09.21` */
export function formatDot(iso: string): string {
  return iso.replaceAll("-", ".");
}

/** `2026-09-21` → `9.21` (카드 한 줄 등 좁은 자리) */
export function formatShort(iso: string): string {
  const d = parseDate(iso);
  return `${d.getMonth() + 1}.${d.getDate()}`;
}

/** `2026-09-21` → `9월 21일` */
export function formatMonthDay(iso: string): string {
  const d = parseDate(iso);
  return `${d.getMonth() + 1}월 ${d.getDate()}일`;
}

export function isIsoDate(value: string | undefined): value is string {
  if (!value || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  // 13월 45일 같은 값은 Date 가 다음 해로 넘겨 버린다 — 되돌려 봐서 같아야 진짜 날짜
  const [y, m, d] = value.split("-").map(Number);
  const date = new Date(Date.UTC(y, m - 1, d));
  return date.getUTCFullYear() === y && date.getUTCMonth() === m - 1 && date.getUTCDate() === d;
}

/** 두 날짜의 일수 차 (b - a). */
export function daysBetween(a: string, b: string): number {
  return Math.round((parseDate(b).getTime() - parseDate(a).getTime()) / 86_400_000);
}

/** 한국 날짜 `YYYY-MM-DD`. Vercel 은 UTC 라 `new Date()` 그대로면 00~09시(KST)에 어제가 된다. */
export function todayIso(): string {
  // en-CA 는 YYYY-MM-DD 로 찍는다
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Seoul",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(new Date());
}

export type StatusTone = "proposed" | "effective" | "upcoming" | "discarded" | "neutral";

export interface StatusView {
  label: string;
  tone: StatusTone;
}

/**
 * 의안 상태 → 화면 표기.
 *
 * '대안반영폐기'는 다른 법안에 흡수된 것이라 **실패가 아니다.**
 * 폐기색을 쓰지 말고 별도 문구와 중립색으로 처리한다.
 */
export function billStatusView(status: BillStatus): StatusView {
  switch (status) {
    case "passed":
      return { label: "통과", tone: "proposed" };
    case "promulgated":
      return { label: "공포", tone: "effective" };
    case "rejected":
      return { label: "부결", tone: "discarded" };
    case "discarded":
      return { label: "폐기", tone: "discarded" };
    case "alternative":
      return { label: "다른 법안에 통합", tone: "neutral" };
    case "withdrawn":
      return { label: "철회", tone: "neutral" };
    case "in_legislation":
      return { label: "체계자구 심사 중", tone: "neutral" };
    case "received":
      return { label: "접수", tone: "neutral" };
    case "in_committee":
      return { label: "심사 중", tone: "neutral" };
    default:
      return { label: "상태 미상", tone: "neutral" };
  }
}

/** 법령 시행 상태 → 화면 표기. */
export function lawStatusView(effectiveDate: string, revisionType?: string | null): StatusView {
  const today = todayIso();
  if (revisionType === "폐지" || revisionType === "일괄폐지" || revisionType === "타법폐지") {
    return { label: effectiveDate <= today ? "폐지" : "폐지 예정", tone: "discarded" };
  }
  if (effectiveDate === today) return { label: "오늘 시행", tone: "effective" };
  if (effectiveDate < today) return { label: "시행 중", tone: "effective" };
  return { label: "시행 예정", tone: "upcoming" };
}

/** `2026-10-04` → `10/4` */
export function formatSlash(iso: string): string {
  const d = parseDate(iso);
  return `${d.getMonth() + 1}/${d.getDate()}`;
}

/** 피드 메타 줄의 '언제' — 오늘 시행 / 10/4 시행 / 10/15 시행 예정 */
export function lawWhen(effectiveDate: string, today = todayIso()): string {
  if (effectiveDate === today) return "오늘 시행";
  return effectiveDate < today ? `${formatSlash(effectiveDate)} 시행` : `${formatSlash(effectiveDate)} 시행 예정`;
}

/** 날짜 상대 표기 — 오늘 / 3일 후 / 2일 전 */
export function relDay(iso: string, today = todayIso()): string {
  const diff = daysBetween(today, iso);
  if (diff === 0) return "오늘";
  return diff > 0 ? `${diff}일 후` : `${-diff}일 전`;
}

/** 의견 마감까지 — 오늘 마감 / 내일 마감 / 6일 남음. 마감일 당일까지 받고, 지났으면 null. */
export function noticeLeft(end: string, today = todayIso()): string | null {
  const diff = daysBetween(today, end);
  if (diff < 0) return null;
  return diff === 0 ? "오늘 마감" : diff === 1 ? "내일 마감" : `${diff}일 남음`;
}

export function addDays(iso: string, days: number): string {
  const d = parseDate(iso);
  d.setDate(d.getDate() + days);
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}

/** 시행 상태 뱃지 — 오늘 시행(채움) / 시행 예정(테두리) / 시행 중·폐지(회색). */
export function lawBadge(effective: string, revision: string | null | undefined, today: string) {
  if (revision?.includes("폐지")) return { label: effective > today ? "폐지 예정" : "폐지", cls: "border border-border bg-sunken text-muted" };
  if (effective === today) return { label: "오늘 시행", cls: "bg-point text-on-point" };
  if (effective > today) return { label: "시행 예정", cls: "border border-point text-point" };
  return { label: "시행 중", cls: "border border-border bg-sunken text-muted" };
}
