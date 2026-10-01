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
  return !!value && /^\d{4}-\d{2}-\d{2}$/.test(value) && !Number.isNaN(parseDate(value).getTime());
}

/** 두 날짜의 일수 차 (b - a). */
export function daysBetween(a: string, b: string): number {
  return Math.round((parseDate(b).getTime() - parseDate(a).getTime()) / 86_400_000);
}

export function todayIso(): string {
  const d = new Date();
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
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
