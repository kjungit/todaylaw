/**
 * 발의 법안 페이지의 기간. 서버 컴포넌트(페이지)와 클라이언트 컴포넌트(칩)가 함께 쓰므로
 * "use client" 모듈이 아닌 여기에 둔다 — 클라이언트 모듈의 값은 서버에서 쓸 수 없다.
 * 법안은 미래에 발의될 수 없으므로 '다음 달'은 없다.
 */
export type BillPeriod = "today" | "week" | "month";

export const BILL_PERIODS: { value: BillPeriod; label: string }[] = [
  { value: "today", label: "오늘" },
  { value: "week", label: "이번 주" },
  { value: "month", label: "이번 달" },
];
