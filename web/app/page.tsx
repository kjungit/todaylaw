import { Suspense } from "react";

import { DateShortcuts } from "@/components/DateShortcuts";
import { DeptFilter } from "@/components/DeptFilter";
import { ItemCard } from "@/components/ItemCard";
import { SyncFooter } from "@/components/SyncFooter";
import { apiSafe } from "@/lib/api";
import { daysBetween, formatDayHeader, formatFull, isIsoDate, todayIso } from "@/lib/format";
import type { BillItem, CalendarDay, DeptOut, LawDay, Shortcut, SyncHealth } from "@/lib/types";

// 데이터가 하루 1~2회만 바뀌므로 캐시 적중률이 매우 높다.
export const revalidate = 3600;

/**
 * 홈 — "오늘부터 어떤 법이 시행되는지" 가 스크롤 없이 바로 보여야 한다 (docs/06 4절).
 *
 * 법률을 앞에 두고, 같은 날 모법과 함께 시행되는 하위법령·직제 규정은 접어 둔다.
 * 3일 후·일주일 후·캘린더는 바로가기, 발의 법안은 하단 링크로만 노출한다.
 */
export default async function Home({
  searchParams,
}: {
  searchParams: Promise<{ date?: string; dept?: string }>;
}) {
  const params = await searchParams;
  const today = todayIso();
  const date = isIsoDate(params.date) ? params.date : today;
  const dept = params.dept;

  const query = new URLSearchParams({ date });
  if (dept) query.set("dept", dept);

  const [day, shortcuts, depts, billsToday, health] = await Promise.all([
    apiSafe<LawDay | null>(`/api/laws/day?${query}`, null),
    apiSafe<Shortcut[]>(`/api/laws/shortcuts?date=${today}`, []),
    apiSafe<DeptOut[]>("/api/laws/departments", []),
    apiSafe<BillItem[]>("/api/bills/today", []),
    apiSafe<SyncHealth | null>("/api/health/sync", null, { revalidate: 300 }),
  ]);

  const total = day?.total ?? 0;
  const shortcutNav = (
    <DateShortcuts shortcuts={shortcuts} current={date} billsToday={billsToday.length} />
  );

  return (
    <>
      <div className="lg:flex lg:gap-10">
        <aside className="hidden w-56 shrink-0 space-y-8 lg:block">
          {shortcutNav}
          <Suspense fallback={null}>
            <DeptFilter depts={depts} selected={dept} />
          </Suspense>
        </aside>

        <div className="min-w-0 flex-1">
          {/* 날짜가 주인공 — 부수 정보로 작게 넣지 않는다 */}
          <header>
            <h1 className="text-display sm:text-display-lg">
              <time dateTime={date}>{formatFull(date)}</time>
            </h1>
            <p className="mt-1 text-body-lg text-muted">
              {headline(today, date)} <span className="tnum">{total}건</span>
            </p>
          </header>

          {!day || total === 0 ? (
            <EmptyState />
          ) : (
            <>
              <div className="mt-6 grid gap-3 lg:grid-cols-2">
                {day.main.map((item) => (
                  <ItemCard key={item.fact.law_id} item={item} />
                ))}
              </div>

              {day.folded.length > 0 && (
                <details className="group mt-8 rounded-xl border border-border">
                  <summary className="flex min-h-[48px] cursor-pointer list-none items-center px-4 text-body text-muted hover:text-text">
                    하위 법령 (시행령·규칙·직제) <span className="tnum ml-1">{day.folded.length}건</span>
                    <span aria-hidden className="ml-auto transition-transform group-open:rotate-180">
                      ▾
                    </span>
                  </summary>
                  <div className="grid gap-3 border-t border-border p-3 lg:grid-cols-2">
                    {day.folded.map((item) => (
                      <ItemCard key={item.fact.law_id} item={item} />
                    ))}
                  </div>
                </details>
              )}
            </>
          )}

          {/* 모바일: 바로가기는 목록 아래에 둔다 — 오늘 시행이 먼저 보여야 한다 */}
          <div className="mt-10 border-t border-border pt-2 lg:hidden">{shortcutNav}</div>
        </div>
      </div>

      <SyncFooter health={health} />
    </>
  );
}

function headline(today: string, date: string): string {
  const diff = daysBetween(today, date);
  if (diff === 0) return "오늘부터 시행";
  if (diff === 3) return "3일 후 시행";
  if (diff === 7) return "일주일 후 시행";
  return diff > 0 ? "시행 예정" : "시행";
}

/** 빈 상태는 다음 행동을 알려준다. */
async function EmptyState() {
  const next = await apiSafe<CalendarDay | null>("/api/calendar/next-effective", null);
  return (
    <div className="mt-8 rounded-xl border border-dashed border-border px-6 py-12 text-center">
      <p className="text-body-lg text-muted">이 날 시행되는 법이 없습니다.</p>
      {next && (
        <p className="mt-2 text-body text-muted">
          다음 시행일은{" "}
          <a href={`/?date=${next.date}`} className="text-brand hover:underline">
            <time dateTime={next.date}>{formatDayHeader(next.date)}</time>
          </a>{" "}
          입니다. ({next.count}건)
        </p>
      )}
    </div>
  );
}
