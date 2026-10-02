import Link from "next/link";

import { Columns } from "@/components/feed/Columns";
import { DetailHeader } from "@/components/feed/DetailHeader";
import { ItemCard } from "@/components/ItemCard";
import { apiSafe } from "@/lib/api";
import { formatDayHeader } from "@/lib/format";
import type { CalendarOut, DateGroup } from "@/lib/types";

export const revalidate = 3600;
export const metadata = { title: "캘린더" };

export default async function CalendarPage({
  searchParams,
}: {
  searchParams: Promise<{ year?: string; month?: string }>;
}) {
  const params = await searchParams;
  const now = new Date();
  const year = Number(params.year) || now.getFullYear();
  const month = Number(params.month) || now.getMonth() + 1;

  const [calendar, groups] = await Promise.all([
    apiSafe<CalendarOut | null>(`/api/calendar?year=${year}&month=${month}`, null),
    apiSafe<DateGroup[]>(
      `/api/laws/effective/grouped?period=${isCurrentMonth(year, month) ? "month" : "month"}`,
      [],
    ),
  ]);

  const counts = new Map(calendar?.days.map((d) => [d.date, d.count]) ?? []);
  const prev = shift(year, month, -1);
  const next = shift(year, month, 1);

  return (
    <Columns>
      <DetailHeader title="캘린더" backHref="/" />
      <div className="px-4 py-4">
      <header className="flex items-baseline gap-3">
        <h1 className="text-display sm:text-display-lg">
          {year}년 {month}월 시행
        </h1>
        <p className="tnum text-caption text-muted">총 {calendar?.total ?? 0}건</p>
      </header>

      <nav className="mt-4 flex gap-2 text-caption">
        <Link href={`/calendar?year=${prev.year}&month=${prev.month}`} className={navClass}>
          ← {prev.month}월
        </Link>
        <Link href={`/calendar?year=${next.year}&month=${next.month}`} className={navClass}>
          {next.month}월 →
        </Link>
      </nav>

      {/*
        시행일은 매월 1일에 몰린다. 히트맵 농도만으로는 정보량이 없어서
        건수를 숫자로 병기하고, 날짜별 리스트를 주(主) 표현으로 둔다.
      */}
      <div className="mt-6 grid grid-cols-7 gap-1" role="grid" aria-label={`${year}년 ${month}월`}>
        {["일", "월", "화", "수", "목", "금", "토"].map((day) => (
          <div key={day} className="pb-1 text-center text-micro text-muted">
            {day}
          </div>
        ))}
        {buildGrid(year, month).map((cell, i) =>
          cell === null ? (
            <div key={`empty-${i}`} />
          ) : (
            <DayCell key={cell} iso={cell} count={counts.get(cell) ?? 0} />
          ),
        )}
      </div>

      {isCurrentMonth(year, month) && groups.length > 0 && (
        <div className="mt-10 space-y-10">
          {groups.map((group) => (
            <section key={group.date}>
              <h2 className="text-title text-muted">
                <time dateTime={group.date}>{formatDayHeader(group.date)}</time>
                <span className="tnum ml-2 text-caption">{group.count}건</span>
              </h2>
              <div className="mt-3 grid gap-3 lg:grid-cols-2">
                {group.items.map((item, i) => (
                  <ItemCard key={i} item={item} />
                ))}
              </div>
            </section>
          ))}
        </div>
      )}
      </div>
    </Columns>
  );
}

function DayCell({ iso, count }: { iso: string; count: number }) {
  const day = Number(iso.slice(8));
  if (count === 0) {
    return (
      <div className="aspect-square rounded-lg border border-border p-1.5 text-center">
        <div className="tnum text-caption text-muted">{day}</div>
      </div>
    );
  }
  // 날짜를 누르면 그 날의 시행 목록(홈과 같은 화면)으로 간다.
  return (
    <Link
      href={`/?date=${iso}`}
      className="aspect-square rounded-lg border border-brand/40 bg-brand-soft p-1.5 text-center hover:border-brand"
    >
      <div className="tnum text-caption">{day}</div>
      <div className="tnum text-micro text-brand">{count}건</div>
    </Link>
  );
}

const navClass =
  "inline-flex min-h-[40px] items-center rounded-lg border border-border px-3 text-muted hover:border-brand hover:text-brand";

function buildGrid(year: number, month: number): (string | null)[] {
  const first = new Date(year, month - 1, 1);
  const days = new Date(year, month, 0).getDate();
  const pad = (n: number) => String(n).padStart(2, "0");
  return [
    ...Array<null>(first.getDay()).fill(null),
    ...Array.from({ length: days }, (_, i) => `${year}-${pad(month)}-${pad(i + 1)}`),
  ];
}

function shift(year: number, month: number, by: number): { year: number; month: number } {
  const d = new Date(year, month - 1 + by, 1);
  return { year: d.getFullYear(), month: d.getMonth() + 1 };
}

function isCurrentMonth(year: number, month: number): boolean {
  const now = new Date();
  return year === now.getFullYear() && month === now.getMonth() + 1;
}
