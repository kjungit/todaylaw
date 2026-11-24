import { ChevronLeft, ChevronRight } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";

import { KeywordPromo, UpcomingList } from "@/components/aside/Widgets";
import { CalendarView, type CalendarSection } from "@/components/CalendarView";
import { Columns } from "@/components/feed/Columns";
import { PageHeader } from "@/components/feed/PageHeader";
import { CompactRow } from "@/components/feed/Post";
import { AccentRow, StickyBar } from "@/components/feed/Rows";
import { PendingSwap } from "@/components/NavPending";
import { CalendarBodySkeleton } from "@/components/feed/Skeletons";
import { SiteFooter } from "@/components/feed/SiteFooter";
import { apiSafe } from "@/lib/api";
import { formatDayHeader, relDay, todayIso } from "@/lib/format";
import { pageMeta } from "@/lib/seo";
import type { CalendarOut, DateGroup, LawItem } from "@/lib/types";

export const revalidate = 3600;

const PER_DAY = 5;

type SearchParams = Promise<{ year?: string; month?: string }>;

async function monthOf(searchParams: SearchParams): Promise<{ year: number; month: number; now: boolean }> {
  const params = await searchParams;
  const today = todayIso();
  const thisYear = Number(today.slice(0, 4));
  const thisMonth = Number(today.slice(5, 7));
  const year = Number(params.year) || thisYear;
  const month = Number(params.month) || thisMonth;
  return { year, month, now: year === thisYear && month === thisMonth };
}

export async function generateMetadata({ searchParams }: { searchParams: SearchParams }): Promise<Metadata> {
  const { year, month, now } = await monthOf(searchParams);
  return pageMeta({
    title: `${year}년 ${month}월 시행 법령 캘린더`,
    description: `${year}년 ${month}월에 시행되는 법률 · 시행령 · 시행규칙을 날짜별로 모았습니다. 날짜를 눌러 그날 바뀌는 법을 확인하세요.`,
    path: now ? "/calendar" : `/calendar?year=${year}&month=${month}`,
    // 달을 끝없이 넘길 수 있어 자료가 있을 만한 범위만 색인한다
    index: Math.abs(year - Number(todayIso().slice(0, 4))) <= 1 && month >= 1 && month <= 12,
  });
}

/** 캘린더 (Calendar / DeskCalendar) — 달력 + 날짜별 목록(하루 5건, 나머지는 날짜별 화면). */
export default async function CalendarPage({
  searchParams,
}: {
  searchParams: SearchParams;
}) {
  const today = todayIso();
  const { year, month } = await monthOf(searchParams);
  const pad = (n: number) => String(n).padStart(2, "0");
  const start = `${year}-${pad(month)}-01`;
  const end = `${year}-${pad(month)}-${pad(new Date(year, month, 0).getDate())}`;

  // 날짜마다 앞의 PER_DAY 건만 받는다 (법률 먼저, count 는 그날 전체). 한 달 전체를 받으면
  // 1일에만 수백 건이라 응답이 MB 단위가 된다.
  const [calendar, groups] = await Promise.all([
    apiSafe<CalendarOut | null>(`/api/calendar?year=${year}&month=${month}`, null),
    apiSafe<DateGroup[]>(`/api/laws/effective/grouped?from=${start}&to=${end}&per_day=${PER_DAY}`, []),
  ]);

  const byDay = new Map(groups.map((g) => [g.date, g]));
  // 오늘 이후(가까운 순) → 지난 날(최근 순)
  const dates = [...byDay.keys()].sort();
  const ordered = [...dates.filter((d) => d >= today), ...dates.filter((d) => d < today).reverse()];

  const sections: CalendarSection[] = ordered.map((date) => {
    const group = byDay.get(date)!;
    const top = group.items as LawItem[];
    const rel = date === today ? "오늘" : date < today ? "시행됨" : relDay(date, today);
    return {
      date,
      count: group.count,
      node: (
        <section>
          <StickyBar
            left={
              <span className="text-[15px] font-bold">
                {formatDayHeader(date)} <span className="text-[13px] font-medium text-muted">· {rel}</span>
              </span>
            }
            right={<b className={date === today ? "tnum font-bold text-point" : "tnum font-bold"}>{group.count}건</b>}
          />
          {top.map((item) => (
            <CompactRow key={item.fact.law_id} item={item} today={today} />
          ))}
          {group.count > PER_DAY && (
            <div className="[&>a]:pl-16">
              <AccentRow href={`/date/${date}`}>{group.count - PER_DAY}건 더 보기</AccentRow>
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

      <PendingSwap fallback={<CalendarBodySkeleton />}>
        <CalendarView
          year={year}
          month={month}
          today={today}
          days={calendar?.days ?? []}
          sections={sections}
          nextMonthHref={`/calendar?year=${next.year}&month=${next.month}`}
          nextMonthLabel={`${next.month}월`}
        />
      </PendingSwap>
      <SiteFooter source="law" />
    </Columns>
  );
}

function shift(year: number, month: number, by: number): { year: number; month: number } {
  const d = new Date(year, month - 1 + by, 1);
  return { year: d.getFullYear(), month: d.getMonth() + 1 };
}
