import { ChevronLeft, ChevronRight } from "lucide-react";
import Link from "next/link";

import { KeywordPromo, UpcomingList } from "@/components/aside/Widgets";
import { CalendarView, type CalendarSection } from "@/components/CalendarView";
import { Columns } from "@/components/feed/Columns";
import { PageHeader } from "@/components/feed/PageHeader";
import { CompactRow } from "@/components/feed/Post";
import { AccentRow, StickyBar } from "@/components/feed/Rows";
import { SiteFooter } from "@/components/feed/SiteFooter";
import { apiSafe } from "@/lib/api";
import { formatDayHeader, relDay, todayIso } from "@/lib/format";
import type { CalendarOut, LawItem } from "@/lib/types";

export const revalidate = 3600;
export const metadata = { title: "캘린더" };

const PER_DAY = 5;

/** 캘린더 (Calendar / DeskCalendar) — 달력 + 날짜별 목록(하루 5건, 나머지는 날짜별 화면). */
export default async function CalendarPage({
  searchParams,
}: {
  searchParams: Promise<{ year?: string; month?: string }>;
}) {
  const params = await searchParams;
  const today = todayIso();
  const year = Number(params.year) || Number(today.slice(0, 4));
  const month = Number(params.month) || Number(today.slice(5, 7));
  const pad = (n: number) => String(n).padStart(2, "0");
  const start = `${year}-${pad(month)}-01`;
  const end = `${year}-${pad(month)}-${pad(new Date(year, month, 0).getDate())}`;

  const [calendar, items] = await Promise.all([
    apiSafe<CalendarOut | null>(`/api/calendar?year=${year}&month=${month}`, null),
    apiSafe<LawItem[]>(`/api/laws/effective?from=${start}&to=${end}`, []),
  ]);

  const byDay = new Map<string, LawItem[]>();
  for (const item of items) {
    const list = byDay.get(item.fact.effective_date) ?? [];
    list.push(item);
    byDay.set(item.fact.effective_date, list);
  }
  // 오늘 이후(가까운 순) → 지난 날(최근 순)
  const dates = [...byDay.keys()].sort();
  const ordered = [...dates.filter((d) => d >= today), ...dates.filter((d) => d < today).reverse()];

  const sections: CalendarSection[] = ordered.map((date) => {
    const list = byDay.get(date)!;
    // 법률을 앞으로
    const top = [...list].sort((a, b) => Number(b.fact.law_type === "법률") - Number(a.fact.law_type === "법률")).slice(0, PER_DAY);
    const rel = date === today ? "오늘" : date < today ? "시행됨" : relDay(date, today);
    return {
      date,
      count: list.length,
      node: (
        <section>
          <StickyBar
            left={
              <span className="text-[15px] font-bold">
                {formatDayHeader(date)} <span className="text-[13px] font-medium text-muted">· {rel}</span>
              </span>
            }
            right={<b className={date === today ? "tnum font-bold text-point" : "tnum font-bold"}>{list.length}건</b>}
          />
          {top.map((item) => (
            <CompactRow key={item.fact.law_id} item={item} today={today} />
          ))}
          {list.length > PER_DAY && (
            <div className="[&>a]:pl-16">
              <AccentRow href={`/date/${date}`}>{list.length - PER_DAY}건 더 보기</AccentRow>
            </div>
          )}
        </section>
      ),
    };
  });

  const prev = shift(year, month, -1);
  const next = shift(year, month, 1);

  return (
    <Columns
      aside={
        <>
          <UpcomingList />
          <KeywordPromo />
        </>
      }
    >
      <PageHeader title="캘린더" subtitle={`${month}월 시행 ${calendar?.total ?? 0}건`} backHref="/" />
      <div className="flex items-center justify-between px-2 pb-1.5 pt-1">
          <Link
            href={`/calendar?year=${prev.year}&month=${prev.month}`}
            className="flex h-11 items-center gap-1 px-2 text-[14px] text-muted hover:text-text"
          >
            <ChevronLeft className="h-4 w-4" strokeWidth={2} />
            {prev.month}월
          </Link>
          <span className="text-[18px] font-bold">
            {year}년 {month}월
          </span>
          <Link
            href={`/calendar?year=${next.year}&month=${next.month}`}
            className="flex h-11 items-center gap-1 px-2 text-[14px] text-muted hover:text-text"
          >
            {next.month}월
            <ChevronRight className="h-4 w-4" strokeWidth={2} />
          </Link>
      </div>

      <CalendarView
        year={year}
        month={month}
        today={today}
        days={calendar?.days ?? []}
        sections={sections}
        nextMonthHref={`/calendar?year=${next.year}&month=${next.month}`}
        nextMonthLabel={`${next.month}월`}
      />
      <SiteFooter source="law" />
    </Columns>
  );
}

function shift(year: number, month: number, by: number): { year: number; month: number } {
  const d = new Date(year, month - 1 + by, 1);
  return { year: d.getFullYear(), month: d.getMonth() + 1 };
}
