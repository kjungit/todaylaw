import { Suspense } from "react";

import { DeptFilter } from "@/components/DeptFilter";
import { ItemCard } from "@/components/ItemCard";
import { KindSegment, type Kind, type Period, PeriodChips } from "@/components/Nav";
import { SyncFooter } from "@/components/SyncFooter";
import { apiSafe } from "@/lib/api";
import { formatDayHeader } from "@/lib/format";
import type { CalendarDay, DateGroup, DeptOut, SyncHealth } from "@/lib/types";

// 데이터가 하루 1~2회만 바뀌므로 캐시 적중률이 매우 높다.
export const revalidate = 3600;

const PERIOD_LABEL: Record<Period, string> = {
  today: "오늘",
  week: "이번 주",
  month: "이번 달",
  next_month: "다음 달",
};

export default async function Home({
  searchParams,
}: {
  searchParams: Promise<{ kind?: string; period?: string; dept?: string }>;
}) {
  const params = await searchParams;
  const kind: Kind = params.kind === "bill" ? "bill" : "law";
  const period = normalizePeriod(params.period, kind);
  const dept = params.dept;

  const query = new URLSearchParams({ period });
  if (dept && kind === "law") query.set("dept", dept);

  const [groups, depts, health] = await Promise.all([
    apiSafe<DateGroup[]>(
      kind === "law"
        ? `/api/laws/effective/grouped?${query}`
        : `/api/bills/grouped?period=${period}`,
      [],
    ),
    apiSafe<DeptOut[]>("/api/laws/departments", []),
    apiSafe<SyncHealth | null>("/api/health/sync", null, { revalidate: 300 }),
  ]);

  const total = groups.reduce((sum, g) => sum + g.count, 0);

  return (
    <>
      <Suspense fallback={null}>
        <div className="space-y-3">
          <KindSegment kind={kind} />
          <PeriodChips kind={kind} period={period} />
        </div>
      </Suspense>

      <div className="mt-8 lg:flex lg:gap-10">
        {kind === "law" && (
          <aside className="hidden w-52 shrink-0 lg:block">
            <Suspense fallback={null}>
              <DeptFilter depts={depts} selected={dept} />
            </Suspense>
          </aside>
        )}

        <div className="min-w-0 flex-1">
          {/* 날짜가 주인공 — 부수 정보로 작게 넣지 않는다 */}
          <div className="flex items-baseline gap-3">
            <h1 className="text-display sm:text-display-lg">
              {PERIOD_LABEL[period]} {kind === "law" ? "시행" : "발의"}
            </h1>
            <p className="tnum text-caption text-muted">총 {total}건</p>
          </div>

          {groups.length === 0 ? (
            <EmptyState kind={kind} />
          ) : (
            <div className="mt-6 space-y-10">
              {groups.map((group) => (
                <section key={group.date}>
                  <h2 className="text-title text-muted">
                    <time dateTime={group.date}>{formatDayHeader(group.date)}</time>
                    <span className="tnum ml-2 text-caption">{group.count}건</span>
                  </h2>
                  {/* 데스크톱 2컬럼 카드 그리드 */}
                  <div className="mt-3 grid gap-3 lg:grid-cols-2">
                    {group.items.map((item) => (
                      <ItemCard key={`${item.type}-${JSON.stringify(item.fact).slice(0, 40)}`} item={item} />
                    ))}
                  </div>
                </section>
              ))}
            </div>
          )}
        </div>
      </div>

      <SyncFooter health={health} />
    </>
  );
}

/** 빈 상태는 다음 행동을 알려준다. */
async function EmptyState({ kind }: { kind: Kind }) {
  const next = kind === "law" ? await apiSafe<CalendarDay | null>("/api/calendar/next-effective", null) : null;
  return (
    <div className="mt-8 rounded-xl border border-dashed border-border px-6 py-12 text-center">
      <p className="text-body-lg text-muted">
        해당 기간에 {kind === "law" ? "시행되는 법" : "발의된 법안"}이 없습니다.
      </p>
      {next && (
        <p className="mt-2 text-body text-muted">
          다음 시행일은 <time dateTime={next.date}>{formatDayHeader(next.date)}</time> 입니다. ({next.count}건)
        </p>
      )}
    </div>
  );
}

function normalizePeriod(value: string | undefined, kind: Kind): Period {
  const allowed: Period[] = kind === "bill"
    ? ["today", "week", "month"]
    : ["today", "week", "month", "next_month"];
  return allowed.includes(value as Period) ? (value as Period) : "today";
}
