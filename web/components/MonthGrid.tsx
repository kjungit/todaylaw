import Link from "next/link";

import { cn } from "@/lib/utils";

const WEEK = ["일", "월", "화", "수", "목", "금", "토"];

/** 한 달 그리드의 칸들 — null 은 앞쪽 빈칸. */
export function monthCells(year: number, month: number): (string | null)[] {
  const first = new Date(year, month - 1, 1);
  const days = new Date(year, month, 0).getDate();
  const pad = (n: number) => String(n).padStart(2, "0");
  return [
    ...Array<null>(first.getDay()).fill(null),
    ...Array.from({ length: days }, (_, i) => `${year}-${pad(month)}-${pad(i + 1)}`),
  ];
}

/** aside 미니 캘린더 (W1). 시행일이 있는 날만 링크. */
export function MonthGrid({
  year,
  month,
  days,
  today,
}: {
  year: number;
  month: number;
  days: { date: string; count: number }[];
  today: string;
  size?: "mini";
}) {
  const counts = new Map(days.map((d) => [d.date, d.count]));
  return (
    <div className="grid grid-cols-7 gap-[3px]">
      {WEEK.map((w) => (
        <span key={w} className="pb-1 text-center text-[11px] font-semibold text-muted">
          {w}
        </span>
      ))}
      {monthCells(year, month).map((iso, i) => {
        if (!iso) return <span key={`b${i}`} />;
        const n = counts.get(iso) ?? 0;
        const day = Number(iso.slice(8));
        const cls = cn(
          "flex min-h-[38px] flex-col items-center justify-center rounded-lg text-[13px]",
          iso === today && "border-[1.5px] border-point font-bold",
          iso < today && n === 0 && "text-muted",
        );
        return n > 0 ? (
          <Link
            key={iso}
            href={`/date/${iso}`}
            aria-label={`${month}월 ${day}일 ${n}건`}
            className={cn(cls, "bg-point/[.08] hover:bg-point/15")}
          >
            <span className="tnum leading-none">{day}</span>
            <span className="tnum mt-0.5 text-[10px] font-bold leading-none text-point">{n}</span>
          </Link>
        ) : (
          <span key={iso} className={cls}>
            <span className="tnum">{day}</span>
          </span>
        );
      })}
    </div>
  );
}
