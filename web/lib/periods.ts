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

/**
 * 기간 이름과 날짜 범위. `anchor` 는 가장 최근 발의일(국회 API 가 하루 늦게 내려줘서 오늘 대신 쓴다).
 * 최근 발의일이 지난주 · 지난달이면 이름도 그렇게 — 월요일에 '이번주 0건' 대신 '지난주 43건'.
 *   최근: "10월 4일 발의" / 주: "9.28 – 10.2" (월요일부터 최근 발의일까지) / 달: "10월"
 */
export function billWindow(period: BillPeriod, anchor: string, today: string): { title: string; range: string } {
  const a = new Date(`${anchor}T00:00:00`);
  const t = new Date(`${today}T00:00:00`);
  if (period === "today") return { title: "최근", range: `${a.getMonth() + 1}월 ${a.getDate()}일 발의` };
  if (period === "month") {
    const gap = (t.getFullYear() - a.getFullYear()) * 12 + t.getMonth() - a.getMonth();
    return { title: gap <= 0 ? "이번달" : gap === 1 ? "지난달" : `${a.getMonth() + 1}월`, range: `${a.getMonth() + 1}월` };
  }
  const monday = (d: Date) => {
    const m = new Date(d);
    m.setDate(d.getDate() - ((d.getDay() + 6) % 7));
    return m;
  };
  const mon = monday(a);
  const weeks = Math.round((monday(t).getTime() - mon.getTime()) / (7 * 86_400_000));
  return {
    title: weeks <= 0 ? "이번주" : weeks === 1 ? "지난주" : `${mon.getMonth() + 1}.${mon.getDate()} 주`,
    range: `${mon.getMonth() + 1}.${mon.getDate()} – ${a.getMonth() + 1}.${a.getDate()}`,
  };
}
