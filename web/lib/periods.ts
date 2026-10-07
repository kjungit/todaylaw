/**
 * 발의 법안 페이지의 기간. 서버 컴포넌트(페이지)와 클라이언트 컴포넌트(칩)가 함께 쓰므로
 * "use client" 모듈이 아닌 여기에 둔다 — 클라이언트 모듈의 값은 서버에서 쓸 수 없다.
 * 법안은 미래에 발의될 수 없으므로 '다음 달'은 없다.
 */
export type BillPeriod = "today" | "week" | "month";

export const BILL_PERIODS: { value: BillPeriod; label: string }[] = [
  { value: "today", label: "최근" }, // 최근 발의일 (국회 API 가 당일분을 다음 날 반영)
  { value: "week", label: "이번 주" },
  { value: "month", label: "이번 달" },
];

/** 탭 부제 — 오늘: "10월 4일 발의" / 이번주: "9.28 – 10.4" (월요일부터) / 이번달: "10월" */
export function periodLabel(period: BillPeriod, today: string): string {
  const d = new Date(`${today}T00:00:00`);
  if (period === "today") return `${d.getMonth() + 1}월 ${d.getDate()}일 발의`;
  if (period === "month") return `${d.getMonth() + 1}월`;
  const mon = new Date(d);
  mon.setDate(d.getDate() - ((d.getDay() + 6) % 7));
  return `${mon.getMonth() + 1}.${mon.getDate()} – ${d.getMonth() + 1}.${d.getDate()}`;
}
